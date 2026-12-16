// Bağımlılık eklemeden çizilen SVG grafikler. Renk tek başına anlam taşımaz: her çubuğun değeri yazıyla da verilir.
import type { ReactNode } from "react";

export interface Seri {
  ad: string;
  renk: string;
  degerler: (number | null)[];
}

const R_GRAF = "var(--vurgu)";
const R_VEKTOR = "var(--sari)";
export const RENKLER = { graf: R_GRAF, vektor: R_VEKTOR, yesil: "var(--yesil)", kirmizi: "var(--kirmizi)", gri: "var(--gri)" };

function Gosterge({ seriler }: { seriler: { ad: string; renk: string }[] }) {
  return (
    <div className="gosterge" aria-hidden="true">
      {seriler.map((s) => (
        <span key={s.ad}>
          <i style={{ background: s.renk }} />
          {s.ad}
        </span>
      ))}
    </div>
  );
}

function bicim(d: number, ondalik: number) {
  return d.toLocaleString("tr-TR", { maximumFractionDigits: ondalik, minimumFractionDigits: ondalik });
}

/** Gruplu dikey çubuk grafik: her kategori için seri başına bir çubuk. */
export function CubukGrafik({
  etiketler,
  seriler,
  ust,
  ondalik = 2,
  birim = "",
  baslik,
  yukseklik = 190,
  dar = false,
}: {
  etiketler: string[];
  seriler: Seri[];
  ust?: number;
  ondalik?: number;
  birim?: string;
  baslik: string;
  yukseklik?: number;
  dar?: boolean;
}) {
  const hepsi = seriler.flatMap((s) => s.degerler).filter((d): d is number => d != null);
  const tavan = ust ?? Math.max(1e-9, ...hepsi) * 1.15;
  const grupG = dar ? 26 : 96;
  const sol = 34, alt = 28, ustBosluk = 16;
  const w = sol + etiketler.length * grupG + 8;
  const h = yukseklik;
  const alan = h - alt - ustBosluk;
  const cubukG = (grupG - (dar ? 6 : 22)) / seriler.length;
  const ozet = etiketler.map((e, i) => `${e}: ${seriler.map((s) => `${s.ad} ${s.degerler[i] == null ? "yok" : bicim(s.degerler[i] as number, ondalik) + birim}`).join(", ")}`).join("; ");
  const cizgiler = [0, 0.5, 1].map((k) => k * tavan);
  return (
    <figure className="grafik">
      <figcaption>{baslik}</figcaption>
      <Gosterge seriler={seriler} />
      <div className="grafik-kaydir">
        <svg viewBox={`0 0 ${w} ${h}`} width={dar ? "100%" : w} height={dar ? undefined : h} style={dar ? { minWidth: 760 } : undefined} role="img" aria-label={`${baslik}. ${ozet}`}>
          {cizgiler.map((c) => {
            const y = ustBosluk + alan - (c / tavan) * alan;
            return (
              <g key={c}>
                <line x1={sol} x2={w} y1={y} y2={y} stroke="var(--cizgi)" strokeWidth={1} />
                <text x={sol - 6} y={y + 3} textAnchor="end" fontSize={9} fill="var(--soluk)">
                  {bicim(c, c < 10 && ondalik > 0 ? 1 : 0)}
                </text>
              </g>
            );
          })}
          {etiketler.map((e, i) => {
            const x0 = sol + i * grupG + (dar ? 3 : 11);
            return (
              <g key={e + i}>
                {seriler.map((s, k) => {
                  const d = s.degerler[i];
                  const bh = d == null ? 0 : Math.max(d > 0 ? 1 : 0, (d / tavan) * alan);
                  const x = x0 + k * cubukG;
                  return (
                    <g key={s.ad}>
                      <rect x={x} y={ustBosluk + alan - bh} width={Math.max(2, cubukG - 2)} height={bh} rx={2} fill={s.renk}>
                        <title>{`${e} · ${s.ad}: ${d == null ? "yok" : bicim(d, ondalik) + birim}`}</title>
                      </rect>
                      {!dar && d != null && (
                        <text x={x + (cubukG - 2) / 2} y={ustBosluk + alan - bh - 4} textAnchor="middle" fontSize={10} fill="var(--soluk2)">
                          {bicim(d, ondalik)}
                        </text>
                      )}
                    </g>
                  );
                })}
                <text x={sol + i * grupG + grupG / 2} y={h - 10} textAnchor="middle" fontSize={dar ? 7 : 11} fill="var(--soluk2)">
                  {e}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </figure>
  );
}

/** Yatay yığılmış çubuk: parçaların toplamı bütünü verir (pasta grafiğinin okunaklı karşılığı). */
export function YigmaCubuk({
  parcalar,
  baslik,
  altYazi,
}: {
  parcalar: { ad: string; deger: number; renk: string }[];
  baslik: string;
  altYazi?: ReactNode;
}) {
  const toplam = parcalar.reduce((t, p) => t + p.deger, 0) || 1;
  const ozet = parcalar.map((p) => `${p.ad}: ${p.deger}`).join(", ");
  return (
    <figure className="grafik">
      <figcaption>{baslik}</figcaption>
      <div className="yigma" role="img" aria-label={`${baslik}. ${ozet}`}>
        {parcalar.map((p) =>
          p.deger > 0 ? (
            <div key={p.ad} style={{ flexGrow: p.deger, background: p.renk }} title={`${p.ad}: ${p.deger}`}>
              <b>{p.deger}</b>
            </div>
          ) : null,
        )}
      </div>
      <ul className="yigma-ad">
        {parcalar.map((p) => (
          <li key={p.ad}>
            <i style={{ background: p.renk }} />
            {p.ad} <b>{p.deger}</b> <span className="iz">(%{Math.round((100 * p.deger) / toplam)})</span>
          </li>
        ))}
      </ul>
      {altYazi}
    </figure>
  );
}

/** Yatay çubuklar: tek değerli, etiketli satırlar (ör. doğru sayfaya ulaşma). */
export function YatayCubuk({
  satirlar,
  ust,
  baslik,
}: {
  satirlar: { ad: string; deger: number; renk: string }[];
  ust: number;
  baslik: string;
}) {
  return (
    <figure className="grafik">
      <figcaption>{baslik}</figcaption>
      <ul className="yatay">
        {satirlar.map((s) => (
          <li key={s.ad}>
            <span>{s.ad}</span>
            <div role="img" aria-label={`${s.ad}: ${s.deger}/${ust}`}>
              <div style={{ width: `${(100 * s.deger) / ust}%`, background: s.renk }} />
            </div>
            <b>
              {s.deger}/{ust}
            </b>
          </li>
        ))}
      </ul>
    </figure>
  );
}
