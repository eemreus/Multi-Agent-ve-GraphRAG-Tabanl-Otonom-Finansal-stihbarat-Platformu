import type { Arastirma, ArastirmaOzet, Deneyler, Graf, Sistem, Yontem } from "./tipler";

export const API_URL: string = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8000";
const ANAHTAR = "paragoz.apiAnahtari";

// Anahtar yalnızca bu sekmenin oturumunda tutulur (sekme kapanınca silinir), localStorage'a yazılmaz.
export function anahtarOku(): string | null {
  try {
    return sessionStorage.getItem(ANAHTAR);
  } catch {
    return null;
  }
}
export function anahtarKaydet(a: string | null): void {
  try {
    if (a) sessionStorage.setItem(ANAHTAR, a);
    else sessionStorage.removeItem(ANAHTAR);
  } catch {
    /* tarayıcı depolamayı engelliyorsa oturum yalnızca bellekte kalır */
  }
}

export class ApiHatasi extends Error {
  constructor(public durum: number, mesaj: string) {
    super(mesaj);
  }
}

// Kullanıcıya hatanın ne olduğunu ve ne yapacağını söyler (ham sunucu metni göstermez).
function durumMesaji(durum: number, detay: string): string {
  switch (durum) {
    case 401:
      return "API anahtarı geçersiz ya da eksik. Çıkış yapıp anahtarı yeniden gir.";
    case 404:
      return "Kayıt bulunamadı. Silinmiş olabilir.";
    case 422:
      return detay || "Girdi geçersiz. Soruyu ve seçimleri kontrol et.";
    case 429:
      return "Çok fazla istek gönderildi. Bir dakika bekleyip tekrar dene.";
    case 501:
      return "Bu özellik şu an açık değil. Sistem mikro servis modunda (docker compose) çalışmalı.";
    // 502/503/504: gateway sebebi söyler (Ollama mı, Neo4j mi, zaman aşımı mı); mesaj kullanıcıya güvenli, ham hata değil.
    case 502:
      return detay || "Ajan servisine ulaşılamadı. Ollama ve graphrag-agent çalışıyor mu? Servisleri başlatıp tekrar dene.";
    case 503:
      return detay || "Model servisi (Ollama) ya da graf veritabanı (Neo4j) çalışmıyor. Servisleri başlatıp tekrar dene.";
    case 504:
      return detay || "Model zamanında cevap vermedi. Biraz bekleyip tekrar dene.";
    default:
      return `Beklenmeyen hata (${durum}). Biraz sonra tekrar dene.`;
  }
}

async function istek<T>(yol: string, secenek: { yontem?: string; govde?: unknown; anahtar?: string } = {}): Promise<T> {
  const anahtar = secenek.anahtar ?? anahtarOku() ?? "";
  const kontrol = new AbortController();
  const zamanAsimi = setTimeout(() => kontrol.abort(), 330_000); // yerel model 15-40 sn sürebilir
  try {
    const r = await fetch(API_URL + yol, {
      method: secenek.yontem ?? "GET",
      headers: { "X-API-Key": anahtar, ...(secenek.govde !== undefined ? { "Content-Type": "application/json" } : {}) },
      body: secenek.govde !== undefined ? JSON.stringify(secenek.govde) : undefined,
      signal: kontrol.signal,
    });
    if (!r.ok) {
      let detay = "";
      try {
        const j = (await r.json()) as { detail?: unknown };
        if (typeof j.detail === "string") detay = j.detail;
      } catch {
        /* gövde JSON değil */
      }
      throw new ApiHatasi(r.status, durumMesaji(r.status, detay));
    }
    return r.status === 204 ? (undefined as T) : ((await r.json()) as T);
  } catch (e) {
    if (e instanceof ApiHatasi) throw e;
    throw new ApiHatasi(0, "API'ye ulaşılamadı. Gateway çalışıyor mu? (docker compose up -d)");
  } finally {
    clearTimeout(zamanAsimi);
  }
}

export const api = {
  saglik: () => istek<{ durum: string }>("/saglik"),
  giris: (anahtar: string) => istek<{ durum: string }>("/giris", { anahtar }),
  listele: (ara: string) => istek<ArastirmaOzet[]>("/arastirmalar" + (ara ? `?ara=${encodeURIComponent(ara)}` : "")),
  getir: (id: string) => istek<Arastirma>(`/arastirmalar/${encodeURIComponent(id)}`),
  olustur: (soru: string, yontem: Yontem, derinlik: number) =>
    istek<Arastirma>("/arastirmalar", { yontem: "POST", govde: { soru, yontem, derinlik } }),
  guncelle: (id: string, alanlar: { baslik?: string; not?: string }) =>
    istek<Arastirma>(`/arastirmalar/${encodeURIComponent(id)}`, { yontem: "PATCH", govde: alanlar }),
  sil: (id: string) => istek<void>(`/arastirmalar/${encodeURIComponent(id)}`, { yontem: "DELETE" }),
  graf: (ara: string, derinlik: number) =>
    istek<Graf>(`/graf?ara=${encodeURIComponent(ara)}&derinlik=${derinlik}&sinir=120`),
  deneyler: () => istek<Deneyler>("/deneyler"),
  sistem: () => istek<Sistem>("/sistem"),
};
