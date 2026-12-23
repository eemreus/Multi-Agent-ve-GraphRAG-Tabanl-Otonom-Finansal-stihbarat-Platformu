import cytoscape, { type Core } from "cytoscape";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { api } from "../api";
import { Bos, Hata, KaynakChip, Yukleniyor } from "../bilesenler/ortak";
import type { Graf as GrafVeri, GrafDugum, GrafIliski } from "../tipler";
import { useYukle } from "../yukle";

// Neo4j etiketleri (src/graphrag/pipeline.py: Company, Person, Event, Location)
const TURLER: Record<string, { ad: string; renk: string }> = {
  Company: { ad: "Şirket", renk: "#6cb4ff" },
  Person: { ad: "Kişi", renk: "#4fd1a0" },
  Event: { ad: "Olay", renk: "#e8c04a" },
  Location: { ad: "Yer", renk: "#b58cf0" },
};
const DIGER = "#8fa2b6";
const renkTur = (t: string) => TURLER[t]?.renk ?? DIGER;

type Secim = { tur: "dugum"; d: GrafDugum } | { tur: "iliski"; i: GrafIliski; kaynakAd: string; hedefAd: string } | null;

export function Graf() {
  const [ara, setAra] = useState("");
  const [aranan, setAranan] = useState("");
  const [derinlik, setDerinlik] = useState(1);
  const { veri, hata, yukleniyor, tekrar } = useYukle<GrafVeri>(() => api.graf(aranan, derinlik), [aranan, derinlik]);
  const [secim, setSecim] = useState<Secim>(null);
  const kapsayici = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);

  useEffect(() => {
    if (!kapsayici.current || !veri || veri.dugumler.length === 0) return;
    const adlar = new Map(veri.dugumler.map((d) => [d.id, d.ad]));
    const cy = cytoscape({
      container: kapsayici.current,
      elements: [
        ...veri.dugumler.map((d) => ({ data: { id: d.id, label: d.ad, tur: d.tur, renk: renkTur(d.tur) } })),
        // n = iliskiler dizisindeki asıl sıra (süzmeden önce), tıklanınca doğru ilişki bulunsun
        ...veri.iliskiler
          .map((i, n) => ({ i, n }))
          .filter(({ i }) => adlar.has(i.kaynak) && adlar.has(i.hedef))
          .map(({ i, n }) => ({ data: { id: `e${n}`, source: i.kaynak, target: i.hedef, label: i.tur, n } })),
      ],
      style: [
        { selector: "node", style: { "background-color": "data(renk)", label: "data(label)", color: "#e6edf5", "font-size": 11, "text-valign": "bottom", "text-margin-y": 5, "text-wrap": "ellipsis", "text-max-width": "110px", width: 26, height: 26 } },
        { selector: "edge", style: { width: 1.5, "line-color": "#3a5670", "target-arrow-color": "#3a5670", "target-arrow-shape": "triangle", "curve-style": "bezier", label: "data(label)", "font-size": 9, color: "#8fa2b6", "text-rotation": "autorotate" } },
        { selector: ":selected", style: { "border-width": 3, "border-color": "#fff", "line-color": "#fff", "target-arrow-color": "#fff" } },
      ],
      layout:
        veri.dugumler.length <= 12
          ? // az düğümde cose düğümleri üst üste yığıyor; halka yerleşimi (en çok bağlantılı düğüm ortada) okunaklı kalıyor
            { name: "concentric", animate: false, fit: true, padding: 70, minNodeSpacing: 70, concentric: (n) => n.degree(), levelWidth: () => 1 }
          : { name: "cose", animate: false, fit: true, padding: 50, nodeRepulsion: () => 40000, idealEdgeLength: () => 110, nodeOverlap: 20, numIter: 1500 },
      minZoom: 0.2,
      maxZoom: 1.2, // az düğümlü grafta aşırı büyümesin
      wheelSensitivity: 0.3,
    });
    cy.on("tap", "node", (e) => {
      const d = veri.dugumler.find((x) => x.id === e.target.id());
      if (d) setSecim({ tur: "dugum", d });
    });
    cy.on("tap", "edge", (e) => {
      const i = veri.iliskiler[e.target.data("n") as number];
      if (i) setSecim({ tur: "iliski", i, kaynakAd: adlar.get(i.kaynak) ?? i.kaynak, hedefAd: adlar.get(i.hedef) ?? i.hedef });
    });
    cy.on("tap", (e) => {
      if (e.target === cy) setSecim(null);
    });
    cyRef.current = cy;
    setSecim(null);
    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, [veri]);

  function ara_(e: FormEvent) {
    e.preventDefault();
    setAranan(ara.trim());
  }

  const turler = veri ? [...new Set(veri.dugumler.map((d) => d.tur))] : [];

  return (
    <>
      <div className="bas">
        <div>
          <h1>Bilgi grafiği</h1>
          <p className="alt">KAP ve haber sayfalarından çıkarılan şirket, kişi, olay ve yer ilişkileri.</p>
        </div>
      </div>
      <div className="graf-duzen">
        <div className="graf-yan">
          <form onSubmit={ara_}>
            <label className="etiket" htmlFor="graf-ara">
              Varlık ara
            </label>
            <input id="graf-ara" className="girdi" placeholder="Örn. Pegasus" value={ara} maxLength={60} onChange={(e) => setAra(e.target.value)} />
            <button className="btn2" type="submit" style={{ marginTop: 10, width: "100%" }}>
              Ara
            </button>
          </form>
          <div>
            <span className="etiket" id="gd-et">
              Derinlik
            </span>
            <div className="segment" role="group" aria-labelledby="gd-et">
              {[1, 2, 3].map((d) => (
                <button key={d} className={derinlik === d ? "a" : ""} aria-pressed={derinlik === d} onClick={() => setDerinlik(d)}>
                  {d}
                </button>
              ))}
            </div>
          </div>
          <div>
            <span className="etiket">Düğüm türleri</span>
            <div className="efsane aciklama">
              {Object.entries(TURLER).map(([k, t]) => (
                <div key={k}>
                  <span className="nokta" style={{ background: t.renk }} />
                  {t.ad}
                </div>
              ))}
            </div>
          </div>
          {veri && (
            <p className="iz">
              {veri.dugumler.length} düğüm, {veri.iliskiler.length} ilişki
              {turler.some((t) => !TURLER[t]) && " (gri: diğer türler)"}
            </p>
          )}
        </div>

        <div className="kart graf-alan" aria-label="Bilgi grafiği alanı">
          {yukleniyor && !veri && <Yukleniyor baslik="Graf yükleniyor…" />}
          {hata && <Hata metin={hata} tekrar={tekrar} />}
          {!hata && veri && veri.dugumler.length === 0 && (
            aranan ? (
              <Bos baslik="Bu aramayla eşleşen varlık yok" metin="Aramayı kısaltmayı dene ya da kutuyu boşaltıp tüm grafı aç." />
            ) : (
              <Bos baslik="Graf henüz boş" metin="Sayfaları grafa yüklemek için: python -m src.graf.ingest --sirket hepsi" />
            )
          )}
          <div ref={kapsayici} className="cy" />
          {secim && (
            <div className="graf-bilgi" role="status">
              {secim.tur === "dugum" ? (
                <>
                  <h3>{secim.d.ad}</h3>
                  <p className="iz">{TURLER[secim.d.tur]?.ad ?? secim.d.tur}</p>
                </>
              ) : (
                <>
                  <h3>
                    {secim.kaynakAd} → {secim.hedefAd}
                  </h3>
                  <p className="iz">
                    {secim.i.tur}
                    {secim.i.guven != null && ` · güven ${secim.i.guven.toLocaleString("tr-TR")}`}
                  </p>
                  {secim.i.kanit && <div className="atif" style={{ marginTop: 12 }}>“{secim.i.kanit}”</div>}
                  {secim.i.sayfalar.length > 0 && (
                    <div className="rozetler">
                      {secim.i.sayfalar.map((s) => (
                        <KaynakChip key={s} kimlik={s} kaynak={secim.i.kaynak_bilgileri?.find((k) => k.source_id === s)} />
                      ))}
                    </div>
                  )}
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
