// Gateway (src/api/main.py) yanıtlarıyla birebir aynı alan adları.
export type Guven = "yuksek" | "orta" | "dusuk" | "kanit_yok" | "atifsiz";
export type Yontem = "graphrag" | "vektor";

export interface Kaynak {
  source_id: string;
  url?: string;
  erisim_tarihi?: string;
  yayinci?: string;
  baslik?: string;
  kaynak_turu?: string;
}

export interface Atif extends Kaynak {
  quote: string;
  otomatik?: boolean;
}

export interface Uyari {
  tur: "celiski" | "dusuk_guvenilirlik" | "dogrulanamayan" | "kismi_calisma";
  mesaj: string;
  ornekler?: Atif[];
}

export interface Yanit {
  cevap: string;
  atiflar: Atif[];
  atilan_atif: number;
  kanit_sayisi: number;
  gecikme_ms: number;
  onbellek: boolean;
  kaynaklar: string[];
  guven: Guven;
  yontem: Yontem;
  derinlik: number;
  token_sayisi: number;
  uyarilar?: Uyari[]; // eski kayıtlarda yok
  kaynak_bilgileri?: Kaynak[];
}

export interface ArastirmaOzet {
  id: string;
  baslik: string;
  soru: string;
  yontem: Yontem;
  derinlik: number | null;
  guven: Guven | null;
  atif_sayisi: number;
  atilan_atif: number;
  kanit_sayisi: number;
  gecikme_ms: number | null;
  not_var: boolean;
  tarih: string | null;
}

export interface Arastirma extends ArastirmaOzet {
  not: string;
  yanit: Yanit;
}

export interface GrafDugum {
  id: string;
  ad: string;
  tur: string;
}

export interface GrafIliski {
  kaynak: string;
  hedef: string;
  tur: string;
  guven: number | null;
  sayfalar: string[];
  kanit: string;
  kaynak_bilgileri?: Kaynak[];
}

export interface Graf {
  dugumler: GrafDugum[];
  iliskiler: GrafIliski[];
}

export interface Deney1Satir {
  tur: string;
  soru: number;
  graphrag: number | null;
  vektor: number | null;
  fark: number;
  kazanc_yuzde: number | null;
}

export interface Deney2Satir {
  derinlik: number;
  soru: number;
  f1: number | null;
  ortalama_sn: number;
}

export interface Deney3Satir {
  durum: string;
  ortalama_sn: number | null;
  model_cagrisi: number;
}

export interface HataAnalizi {
  n: number;
  gruplar: Record<"dogru" | "kismi" | "sayfa_yok" | "sayfa_var_yanlis", number>;
  sayfa_graf: number;
  sayfa_vektor: number;
  yalniz_vektor_buldu: number;
  yalniz_graf_atifta: number;
  graf_kazandi: number;
  vektor_kazandi: number;
  esit: number;
  f1_graf: number;
  f1_vektor: number;
  ortanca_gecikme_ms: number;
  turler: { tur: string; soru: number; f1_graf: number; f1_vektor: number }[];
  sorular: { id: string; tur: string; f1_graf: number; f1_vektor: number; grup: string }[];
}

export interface Deneyler {
  model: string | null;
  soru_sayisi?: number;
  deney1: { durum: "olculdu" | "bekliyor"; satirlar: Deney1Satir[] };
  deney2: { durum: "olculdu" | "bekliyor"; satirlar: Deney2Satir[] };
  deney3: { durum: "olculdu" | "bekliyor"; satirlar: Deney3Satir[] };
  hata_analizi?: HataAnalizi | null;
}

export interface TelemetriOzet {
  model_istegi: number;
  onbellek_isabeti: number;
  hata: number;
  p50_ms: number | null;
  p95_ms: number | null;
  toplam_girdi_token: number;
  toplam_cikti_token: number;
}

export interface Bilesen {
  durum: "ok" | "hata" | "model_yok";
  model?: string;
  yuklu?: boolean;
  kod?: string;
  mesaj?: string;
}

/** GET /sistem içindeki bileşen durumu. Ajana ulaşılamazsa yalnızca `ajan` dolu gelir. */
export interface Bilesenler {
  model?: Bilesen;
  graf?: Bilesen;
  ajan?: Bilesen;
  hibrit?: boolean;
  gomme?: boolean;
  motor?: "v2" | "klasik";
  sayfa_sayisi?: number;
}

export interface Sistem {
  durum: string;
  saat: number;
  telemetri: TelemetriOzet | null;
  bilesenler?: Bilesenler | null;
  hedefler: {
    soru_sayisi: number;
    kaynak?: string;
    olcutler: { ad: string; olculen: string; hedef: string; karsilandi: boolean | null }[];
  } | null;
}
