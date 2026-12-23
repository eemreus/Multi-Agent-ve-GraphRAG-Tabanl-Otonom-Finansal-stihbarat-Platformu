# ParaGöz arayüzü (Hafta 5)

React + TypeScript + Vite, bilgi grafiği için Cytoscape.js, stil için düz CSS (`src/stil.css`). Ekranlar Figma'daki "Hafta 5 · Gerçek sisteme göre" sayfasına göre yazıldı (`docs/09-mockup.md`).

## Çalıştırma

Önce backend: `docker compose up -d --build` (kök klasörde), ilk kez `alembic upgrade head`. Sonra:

```powershell
cd frontend
npm install
npm run dev        # http://localhost:5173
```

API adresi varsayılan `http://localhost:8000`; değiştirmek için `.env.example` dosyasını `.env` olarak kopyala. Giriş ekranında API anahtarı istenir (proje kökündeki `.env` içindeki `API_KEYS`; `kur.ps1` ekrana yazar). Anahtar yalnızca sekme açıkken `sessionStorage`'da durur.

Tarayıcıda hazır sürüm istersen: `docker compose --profile arayuz up -d --build`, sonra http://localhost:5173.

## Komutlar

| Komut | İş |
|---|---|
| `npm run dev` | Geliştirme sunucusu |
| `npm run typecheck` | TypeScript denetimi |
| `npm run build` | Denetim + üretim derlemesi (`dist/`) |

## Klasörler

| Yol | İş |
|---|---|
| `src/api.ts` | Gateway istemcisi, hata kodlarını Türkçe mesaja çevirir |
| `src/tipler.ts` | API yanıt tipleri (`src/api/main.py` ile aynı alan adları) |
| `src/sayfalar/` | Giriş, Araştırmalarım, Yeni soru, Cevap, Graf, Deneyler, Sistem |
| `src/bilesenler/` | Yerleşim ve ortak parçalar (mühür, kaynak çipi, boş/yükleniyor/hata durumları, silme onayı) |
| `src/yonlendirme.ts` | `#/...` tabanlı küçük yönlendirici |
