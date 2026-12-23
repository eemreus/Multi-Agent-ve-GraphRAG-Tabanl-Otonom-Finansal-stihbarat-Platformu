# ParaGöz: Windows için tek komutla kurulum ve çalıştırma.
#   powershell -ExecutionPolicy Bypass -File .\kur.ps1                       # kur ve çalıştır
#   powershell -ExecutionPolicy Bypass -File .\kur.ps1 -VeriZip C:\veri.zip  # sayfa arşivinden kur
#   powershell -ExecutionPolicy Bypass -File .\kur.ps1 -Olc                  # ek olarak otomatik deneyi çalıştır
# Tekrar çalıştırmak güvenlidir: yapılmış adımlar atlanır.
param(
    [string]$VeriZip = "",
    [switch]$Olc,
    [switch]$GrafAtla,
    [int]$SureDk = 90
)
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

function Adim($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }
function Dur($m) { Write-Host "`nHATA: $m" -ForegroundColor Red; exit 1 }
function Kontrol($ne) { if ($LASTEXITCODE -ne 0) { Dur "$ne başarısız oldu (çıkış kodu $LASTEXITCODE). Yukarıdaki mesaja bakın." } }

Adim "Gerekli programlar denetleniyor"
$eksik = @()
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { $eksik += "winget install -e --id Docker.DockerDesktop" }
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { $eksik += "winget install -e --id Ollama.Ollama" }
$python = $null
foreach ($aday in @("py", "python")) {
    if (Get-Command $aday -ErrorAction SilentlyContinue) {
        & $aday -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
        if ($LASTEXITCODE -eq 0) { $python = $aday; break }
    }
}
if (-not $python) { $eksik += "winget install -e --id Python.Python.3.12" }
if ($eksik.Count -gt 0) {
    Write-Host "Eksik programlar var. Şu komutları çalıştırın, bilgisayarı yeniden başlatın, sonra kur.ps1'i tekrar çalıştırın:" -ForegroundColor Yellow
    $eksik | ForEach-Object { Write-Host "  $_" }
    exit 1
}
docker info | Out-Null
if ($LASTEXITCODE -ne 0) { Dur "Docker çalışmıyor. Docker Desktop'ı açın, sol altta 'Engine running' yazınca tekrar deneyin." }
ollama list | Out-Null
if ($LASTEXITCODE -ne 0) { Dur "Ollama çalışmıyor. Başlat menüsünden Ollama'yı açıp tekrar deneyin." }

Adim "Ayar dosyası (.env)"
if (Test-Path .env) {
    Write-Host ".env var, değiştirilmiyor."
    foreach ($ad in @("NEO4J_PASSWORD", "POSTGRES_PASSWORD", "API_KEYS", "INTERNAL_TOKEN")) {
        if (-not (Select-String -Path .env -Pattern "^\s*$ad=.+" -Quiet)) { Dur ".env dosyasında $ad boş. Doldurun ya da .env'i silip betiği yeniden çalıştırın." }
    }
} else {
    function Rastgele {
        $b = New-Object byte[] 18
        [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
        -join ($b | ForEach-Object { $_.ToString("x2") })
    }
    $neo = Rastgele; $pg = Rastgele; $api = Rastgele; $ic = Rastgele; $sx = Rastgele
    # Daha önce kurulmuş veritabanı birimleri eski parolayla oluşturulmuştur; parola değişirse açılamazlar.
    $eskiNeo = docker volume ls -q --filter "label=com.docker.compose.volume=neo4j_data"
    $eskiPg = docker volume ls -q --filter "label=com.docker.compose.volume=postgres_data"
    if ($eskiNeo) { $neo = "paragoz-dev-sifre"; Write-Host "Eski Neo4j verisi bulundu; parolası korunuyor." -ForegroundColor Yellow }
    if ($eskiPg) { $pg = "paragoz-dev-sifre"; Write-Host "Eski PostgreSQL verisi bulundu; parolası korunuyor." -ForegroundColor Yellow }
    $metin = Get-Content .env.example -Raw -Encoding UTF8
    $metin = $metin -replace "(?m)^NEO4J_PASSWORD=.*$", "NEO4J_PASSWORD=$neo"
    $metin = $metin -replace "(?m)^POSTGRES_PASSWORD=.*$", "POSTGRES_PASSWORD=$pg"
    $metin = $metin -replace "(?m)^API_KEYS=.*$", "API_KEYS=$api"
    $metin = $metin -replace "(?m)^INTERNAL_TOKEN=.*$", "INTERNAL_TOKEN=$ic"
    $metin = $metin -replace "(?m)^SEARXNG_SECRET=.*$", "SEARXNG_SECRET=$sx"
    $metin = $metin -replace "(?m)^DATABASE_URL=.*$", "DATABASE_URL=postgresql+psycopg://paragoz:$pg@localhost:5432/paragoz"
    [System.IO.File]::WriteAllText((Join-Path $PSScriptRoot ".env"), $metin, (New-Object System.Text.UTF8Encoding $false))
    Write-Host ".env rastgele parolalarla oluşturuldu."
}

Adim "Python ortamı"
if (-not (Test-Path .venv\Scripts\python.exe)) { & $python -m venv .venv; Kontrol "Sanal ortam oluşturma" }
$vpy = ".\.venv\Scripts\python.exe"
& $vpy -m pip install -q --disable-pip-version-check -r requirements.txt
Kontrol "pip install"

Adim "Modeller (ilk seferde birkaç GB indirilir)"
$modeller = @("llama3.1:8b", "bge-m3")
if ($Olc) { $modeller += @("qwen2.5:7b", "gemma3:4b") }
foreach ($m in $modeller) { ollama pull $m; Kontrol "ollama pull $m" }

Adim "Kaynak sayfa metinleri"
$metinVar = @(Get-ChildItem data\ham\*\*.txt -ErrorAction SilentlyContinue).Count
if ($VeriZip) {
    & $vpy -m src.toplama.indir --zip $VeriZip; Kontrol "Arşivden veri açma"
} elseif ($metinVar -eq 0) {
    Write-Host "Sayfalar adreslerinden indiriliyor (yaklaşık 5-10 dakika)."
    & $vpy -m src.toplama.indir; Kontrol "Sayfa indirme"
} else {
    Write-Host "$metinVar sayfa metni zaten var."
}

Adim "Veritabanları (Neo4j, PostgreSQL, Redis)"
docker compose up -d --wait neo4j postgres redis
Kontrol "docker compose up"

if (-not $GrafAtla) {
    Adim "Bilgi grafiği (ilk seferde sayfa başına bir model çağrısı: 30-90 dakika sürebilir)"
    & $vpy -m src.graf.ingest --sirket hepsi
    Kontrol "Graf yükleme"
}

if ($Olc) {
    Adim "Otomatik deney (en fazla yaklaşık $SureDk dakika ayar denemesi)"
    & $vpy -m src.olcum.otomatik --sure-dk $SureDk
    if ($LASTEXITCODE -ne 0) { Write-Host "Otomatik deney tamamlanamadı; uygulama varsayılan ayarla başlatılıyor." -ForegroundColor Yellow }
}

Adim "Uygulama başlatılıyor"
docker compose --profile arayuz up -d --build --wait
Kontrol "docker compose up"

# Konteyner, ana makinedeki Ollama'ya ulaşabiliyor mu? (varsaymak yerine denenir)
docker compose exec -T graphrag-agent python -c "import urllib.request as u; u.urlopen('http://host.docker.internal:11434/api/tags', timeout=5)"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Konteynerler Ollama'ya ulaşamıyor. Şunu yapın: 1) setx OLLAMA_HOST 0.0.0.0  2) Ollama'yı tamamen kapatıp yeniden açın." -ForegroundColor Yellow
}

$anahtar = ((Select-String -Path .env -Pattern "^API_KEYS=(.+)$").Matches[0].Groups[1].Value -split ",")[0]
Write-Host "`nHazır." -ForegroundColor Green
Write-Host "  Arayüz:       http://localhost:5173"
Write-Host "  Giriş anahtarı: $anahtar"
Write-Host "  API belgeleri: http://localhost:8000/docs"
Write-Host "  Durdurmak için: docker compose --profile arayuz down"
Start-Process "http://localhost:5173"
