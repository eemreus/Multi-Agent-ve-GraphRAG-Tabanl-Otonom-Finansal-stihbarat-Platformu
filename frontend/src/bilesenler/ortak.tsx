import type { ReactNode } from "react";

import type { Guven, Kaynak } from "../tipler";

const ETIKET: Record<Guven, string> = {
  yuksek: "Yüksek",
  orta: "Orta",
  dusuk: "Düşük",
  kanit_yok: "Kanıt",
  atifsiz: "Atıfsız",
};

// Güven mührü: renk + yazı + atıf sayısı (renk tek başına anlam taşımaz).
export function Muhur({ guven, atif, buyuk }: { guven: Guven | null; atif: number; buyuk?: boolean }) {
  const g: Guven = guven ?? "kanit_yok";
  const alt = g === "kanit_yok" ? "yok" : g === "atifsiz" ? "vektör" : atif > 0 ? `${atif} atıf` : "atıf yok";
  return (
    <div className={`muhur ${g}${buyuk ? " buyuk" : ""}`} role="img" aria-label={`Güven: ${ETIKET[g]}, ${alt}`}>
      <b>{ETIKET[g]}</b>
      <span>{alt}</span>
    </div>
  );
}

const TUR_ADI: Record<string, string> = {
  resmi: "resmi kaynak",
  ajans: "haber ajansı",
  haber: "haber sitesi",
  finans_portali: "finans portalı",
  ansiklopedi: "ansiklopedi",
};

/** REQ-03: kaynağın adı, türü ve erişim tarihi; adresi varsa yeni sekmede açılan bağlantı. */
export function KaynakChip({ no, kimlik, kaynak }: { no?: number; kimlik: string; kaynak?: Kaynak }) {
  const tarih = tarihYaz(kaynak?.erisim_tarihi ?? null);
  // yalnızca http(s) adresleri bağlantı olur (javascript: gibi adresler açılmaz)
  const url = /^https?:\/\//i.test(kaynak?.url ?? "") ? kaynak?.url : undefined;
  const icerik = (
    <>
      {no !== undefined && <b>[{no}]</b>}
      {kaynak?.yayinci || kimlik}
      {kaynak?.kaynak_turu && <span className="iz">{TUR_ADI[kaynak.kaynak_turu] ?? kaynak.kaynak_turu}</span>}
      {tarih && <span className="iz">erişim: {tarih}</span>}
    </>
  );
  return url ? (
    <a className="chip" href={url} target="_blank" rel="noreferrer noopener" title={kaynak?.baslik || url}>
      {icerik}
      <span aria-hidden="true">↗</span>
    </a>
  ) : (
    <span className="chip" title={kimlik}>
      {icerik}
    </span>
  );
}

export function Bos({ baslik, metin, eylem }: { baslik: string; metin: string; eylem?: ReactNode }) {
  return (
    <div className="kart durum">
      <strong>{baslik}</strong>
      <span className="iz">{metin}</span>
      {eylem}
    </div>
  );
}

export function Yukleniyor({ baslik = "Yükleniyor…", metin }: { baslik?: string; metin?: string }) {
  return (
    <div className="kart durum" role="status" aria-live="polite">
      <div className="cubuk">
        <i />
      </div>
      <strong>{baslik}</strong>
      {metin && <span className="iz">{metin}</span>}
    </div>
  );
}

export function Hata({ metin, tekrar }: { metin: string; tekrar?: () => void }) {
  return (
    <div className="kart durum hata" role="alert">
      <strong>Bir sorun çıktı</strong>
      <span className="alt" style={{ marginTop: 0 }}>
        {metin}
      </span>
      {tekrar && (
        <button className="btn2" onClick={tekrar}>
          Tekrar dene
        </button>
      )}
    </div>
  );
}

export function SilOnayi({
  soru,
  onayla,
  vazgec,
  bekliyor,
}: {
  soru: string;
  onayla: () => void;
  vazgec: () => void;
  bekliyor: boolean;
}) {
  const kisa = soru.length > 70 ? soru.slice(0, 70) + "…" : soru;
  return (
    <div className="modal-arka" role="dialog" aria-modal="true" aria-labelledby="sil-baslik">
      <div className="modal">
        <h3 id="sil-baslik">Bu araştırma silinsin mi?</h3>
        <p>“{kisa}” cevabıyla birlikte kalıcı olarak silinir.</p>
        <div className="dugmeler">
          <button className="btn3" onClick={onayla} disabled={bekliyor} autoFocus={false}>
            {bekliyor ? "Siliniyor…" : "Evet, sil"}
          </button>
          <button className="btn2" onClick={vazgec} disabled={bekliyor}>
            Vazgeç
          </button>
        </div>
      </div>
    </div>
  );
}

export const sn = (ms: number | null | undefined): string =>
  ms == null ? "—" : `${(ms / 1000).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} sn`;

export const sayi = (n: number | null | undefined, hane = 3): string =>
  n == null ? "—" : n.toLocaleString("tr-TR", { minimumFractionDigits: hane, maximumFractionDigits: hane });

export function tarihYaz(iso: string | null): string {
  if (!iso) return "";
  const t = new Date(iso);
  return Number.isNaN(t.getTime())
    ? ""
    : t.toLocaleDateString("tr-TR", { day: "numeric", month: "short", year: "numeric" });
}
