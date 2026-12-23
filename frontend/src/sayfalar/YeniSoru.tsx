import { useEffect, useRef, useState } from "react";

import { ApiHatasi, api } from "../api";
import { Hata, Yukleniyor } from "../bilesenler/ortak";
import type { Yontem } from "../tipler";
import { git } from "../yonlendirme";

const MIN = 3;
const MAKS = 500;
// Test setinden gerçek sorular (data/test_seti/sorular.csv)
const ORNEKLER = [
  "Pegasus'un sermayesinin yüzde kaçı Esas Holding A.Ş.'ye aittir?",
  "THY'nin Air Europa'ya dönüştürülebilir borç olarak yatıracağı tutar nedir?",
  "Koç Holding'in 2026'nın 9 ayındaki kombine yatırım tutarı nedir?",
];

export function YeniSoru() {
  const [soru, setSoru] = useState("");
  const [yontem, setYontem] = useState<Yontem>("graphrag");
  const [derinlik, setDerinlik] = useState(2);
  const [bekliyor, setBekliyor] = useState(false);
  const [gecen, setGecen] = useState(0);
  const [hata, setHata] = useState<string | null>(null);
  const bagli = useRef(true);

  useEffect(() => () => void (bagli.current = false), []);
  useEffect(() => {
    if (!bekliyor) return;
    setGecen(0);
    const t = setInterval(() => setGecen((g) => g + 1), 1000);
    return () => clearInterval(t);
  }, [bekliyor]);

  const uzunluk = soru.trim().length;
  const gecerli = uzunluk >= MIN && uzunluk <= MAKS;

  async function gonder() {
    if (!gecerli || bekliyor) return;
    setBekliyor(true);
    setHata(null);
    try {
      const k = await api.olustur(soru.trim(), yontem, derinlik);
      git(`arastirma/${k.id}`);
    } catch (e) {
      if (bagli.current) setHata(e instanceof ApiHatasi ? e.message : "Beklenmeyen hata.");
    } finally {
      if (bagli.current) setBekliyor(false);
    }
  }

  return (
    <div style={{ maxWidth: 980, display: "flex", flexDirection: "column", gap: 20 }}>
      <div>
        <h1>Yeni soru</h1>
        <p className="alt">Türkçe sor. Cevap yalnızca kaynak sayfalarda geçen bilgiden üretilir.</p>
      </div>
      <form
        className="kart"
        onSubmit={(e) => {
          e.preventDefault();
          void gonder();
        }}
      >
        <label className="etiket" htmlFor="soru">
          Sorun
        </label>
        <textarea
          id="soru"
          className="girdi"
          rows={4}
          value={soru}
          maxLength={MAKS + 50}
          placeholder="Örn. Murat Şeker daha önce hangi görevlerde bulundu?"
          onChange={(e) => setSoru(e.target.value)}
          disabled={bekliyor}
          aria-describedby="sayac"
        />
        <div id="sayac" className="iz" style={{ marginTop: 8, color: uzunluk > MAKS ? "#f08a8a" : undefined }}>
          {MIN}–{MAKS} karakter. {uzunluk} / {MAKS}
        </div>
        <div style={{ display: "flex", gap: 40, marginTop: 22, flexWrap: "wrap" }}>
          <div>
            <span className="etiket" id="yontem-et">
              Yöntem
            </span>
            <div className="segment" role="group" aria-labelledby="yontem-et">
              {(["graphrag", "vektor"] as const).map((y) => (
                <button type="button" key={y} className={yontem === y ? "a" : ""} aria-pressed={yontem === y} onClick={() => setYontem(y)} disabled={bekliyor}>
                  {y === "graphrag" ? "GraphRAG" : "Vektör RAG"}
                </button>
              ))}
            </div>
          </div>
          <div>
            <span className="etiket" id="derinlik-et">
              Graf derinliği
            </span>
            <div className="segment" role="group" aria-labelledby="derinlik-et">
              {[1, 2, 3].map((d) => (
                <button type="button" key={d} className={derinlik === d ? "a" : ""} aria-pressed={derinlik === d} disabled={bekliyor || yontem === "vektor"} onClick={() => setDerinlik(d)}>
                  {d}
                </button>
              ))}
            </div>
          </div>
        </div>
        {yontem === "vektor" && (
          <p className="iz" style={{ marginTop: 12 }}>
            Vektör RAG graf kullanmaz ve atıf üretmez; GraphRAG ile karşılaştırmak için çalışır.
          </p>
        )}
        <div style={{ display: "flex", gap: 14, marginTop: 26, alignItems: "center" }}>
          <button className="btn" type="submit" disabled={!gecerli || bekliyor}>
            Cevapla
          </button>
          <span className="iz">Yerel model kullanılır; süre ekran kartına bağlıdır, ilk soru daha uzun sürer.</span>
        </div>
      </form>
      {bekliyor && <Yukleniyor baslik="Cevap hazırlanıyor…" metin={`${gecen} sn geçti. Yerel model çalışıyor, sayfayı kapatma.`} />}
      {hata && <Hata metin={hata} tekrar={() => void gonder()} />}
      <div className="kart">
        <h3>Örnek sorular</h3>
        <div style={{ display: "flex", flexDirection: "column", gap: 10, alignItems: "flex-start" }}>
          {ORNEKLER.map((o) => (
            <button type="button" className="chip" key={o} onClick={() => setSoru(o)} disabled={bekliyor}>
              {o}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
