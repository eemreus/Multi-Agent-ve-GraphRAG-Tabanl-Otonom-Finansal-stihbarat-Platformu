# Çalıştırma rehberi (sıfır kurulu Windows bilgisayar)

Komutlar **PowerShell** içindir. Ekran kartı önerisi: 8 GB ya da üstü NVIDIA (RTX 3060 / 4060). Boş disk: en az 20 GB.

## 1. Programları kur (bir kez)

PowerShell'i aç ve sırayla çalıştır:

```powershell
winget install -e --id Git.Git
winget install -e --id Python.Python.3.12
winget install -e --id Docker.DockerDesktop
winget install -e --id Ollama.Ollama
winget install -e --id Microsoft.VisualStudioCode   # isteğe bağlı, yalnızca kodu incelemek için
```

Sonra **bilgisayarı yeniden başlat**. Docker Desktop'ı aç, ilk açılıştaki soruları geç ve sol altta "Engine running" yazmasını bekle (WSL güncellemesi isterse `wsl --update` çalıştır). Ollama'yı Başlat menüsünden bir kez aç.

Node.js gerekmez: arayüz Docker içinde derlenir.

## 2. Projeyi indir

```powershell
cd $HOME\Documents
git clone https://github.com/eemreus/Multi-Agent-ve-GraphRAG-Tabanl-Otonom-Finansal-stihbarat-Platformu.git paragoz
cd paragoz
```

Değişiklikler henüz `main` dalına birleştirilmediyse klondan sonra: `git checkout feat/uretim-kalitesi`

## 3. Tek komutla kur ve çalıştır

Elinde sayfa metinleri arşivi (Sıla'nın zip'i) varsa onu kullan; ölçümler eskileriyle karşılaştırılabilir olur:

```powershell
powershell -ExecutionPolicy Bypass -File .\kur.ps1 -VeriZip C:\Users\<kullanıcı>\Downloads\veri.zip -Olc
```

Arşiv yoksa sayfalar adreslerinden yeniden indirilir (bazıları değişmiş ya da kaldırılmış olabilir; betik sayısını yazar):

```powershell
powershell -ExecutionPolicy Bypass -File .\kur.ps1 -Olc
```

`-Olc` otomatik deneyi de çalıştırır (ölçmeden yalnızca çalıştırmak için bu anahtarı kaldır).

Betik şunları yapar: programları denetler → `.env` dosyasını rastgele parolalarla üretir → Python ortamını kurar → modelleri indirir → sayfa metinlerini hazırlar → veritabanlarını başlatır → bilgi grafiğini doldurur → (`-Olc`) deneyi çalıştırır → arayüzü açar. Sonunda **giriş anahtarını** ekrana yazar.

İlk kurulum uzun sürer (indirmeler ve sayfa başına bir model çağrısıyla graf yükleme). Yarıda kesilirse aynı komutu tekrar çalıştır, yapılan işler atlanır.

| Adres | Ne |
|---|---|
| http://localhost:5173 | Arayüz |
| http://localhost:8000/docs | API belgeleri |
| http://localhost:7474 | Neo4j tarayıcısı (kullanıcı `neo4j`, parola `.env` içinde) |

## 4. Sonraki günler

```powershell
docker compose --profile arayuz up -d     # başlat (Docker Desktop ve Ollama açık olmalı)
docker compose --profile arayuz down      # durdur (veriler silinmez)
```

## 5. Ölçüm ve ayar

```powershell
.venv\Scripts\python -m src.olcum.otomatik                  # ayarları dener, en iyisini seçer, 40 soruyu ölçer
.venv\Scripts\python -m src.olcum.otomatik --sadece-erisim  # yalnızca arama aşaması (hızlı)
docker compose restart graphrag-agent gateway               # seçilen ayarı servislere uygula
```

Rapor: `results\otomatik-rapor.md`. Seçilen ayar: `results\ayar.json`.

## Sorun çıkarsa

| Belirti | Çözüm |
|---|---|
| `port is already allocated` | Aynı portu kullanan eski bir kurulum açık. Eski proje klasöründe `docker compose down`. |
| `container name ... already in use` | Eski klasörden kalan konteynerler var: o klasörde `docker compose down`. |
| Neo4j ya da PostgreSQL parola hatası | Eski veritabanı birimi farklı parolayla oluşturulmuş. Eski parolayı `.env`'e yaz. |
| Arayüzde "Model servisine ulaşılamadı" | Ollama açık mı? Betik uyardıysa `setx OLLAMA_HOST 0.0.0.0`, sonra Ollama'yı kapatıp aç. |
| Cevap çok yavaş | `ollama ps`: PROCESSOR sütunu `100% GPU` olmalı. Değilse `.env` içine `OLLAMA_EMBED_CPU=1` yaz. |
