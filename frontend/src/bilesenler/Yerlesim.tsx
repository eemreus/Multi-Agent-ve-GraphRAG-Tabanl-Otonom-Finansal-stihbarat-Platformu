import type { ReactNode } from "react";

import { anahtarKaydet, anahtarOku } from "../api";
import { git } from "../yonlendirme";

const MENU: { yol: string; ad: string; eslesen: string[] }[] = [
  { yol: "arastirmalar", ad: "Araştırmalarım", eslesen: ["arastirmalar", "arastirma"] },
  { yol: "yeni", ad: "Yeni soru", eslesen: ["yeni"] },
  { yol: "graf", ad: "Bilgi grafiği", eslesen: ["graf"] },
  { yol: "deneyler", ad: "AI deneyleri", eslesen: ["deneyler"] },
  { yol: "sistem", ad: "Sistem ve ölçüm", eslesen: ["sistem"] },
];

export function Yerlesim({ rota, cikis, children }: { rota: string[]; cikis: () => void; children: ReactNode }) {
  const anahtar = anahtarOku() ?? "";
  return (
    <div className="uygulama">
      <aside className="yan">
        <div className="logo">
          <i />
          ParaGöz
        </div>
        <nav className="menu" aria-label="Ana menü">
          {MENU.map((m) => (
            <a
              key={m.yol}
              href={`#/${m.yol}`}
              className={m.eslesen.includes(rota[0] ?? "") ? "aktif" : ""}
              aria-current={m.eslesen.includes(rota[0] ?? "") ? "page" : undefined}
            >
              {m.ad}
            </a>
          ))}
        </nav>
        <div className="kullanici">
          <div className="avatar" aria-hidden="true">
            API
          </div>
          <div>
            <b>Oturum açık</b>
            <span>Anahtar ····{anahtar.slice(-4)}</span>
          </div>
          <button
            className="cikis"
            onClick={() => {
              anahtarKaydet(null);
              cikis();
              git("giris");
            }}
          >
            Çıkış
          </button>
        </div>
      </aside>
      <main className="ana">{children}</main>
    </div>
  );
}
