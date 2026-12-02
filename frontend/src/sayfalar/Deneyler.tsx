import type { ReactNode } from "react";

import { api } from "../api";
import { Hata, Yukleniyor, sayi } from "../bilesenler/ortak";
import { useYukle } from "../yukle";

function Bekliyor({ komut }: { komut: string }) {
  return (
    <p className="bekliyor" style={{ padding: "8px 0" }}>
      Ölçüm bekliyor. Servisler açıkken <code>{komut}</code> komutunu çalıştır.
    </p>
  );
}

function Kart({ baslik, aciklama, children }: { baslik: string; aciklama: string; children: ReactNode }) {
  return (
    <section className="kart">
      <h3 style={{ marginBottom: 4 }}>{baslik}</h3>
      <p className="iz" style={{ marginBottom: 12 }}>
        {aciklama}
      </p>
      {children}
    </section>
  );
}

export function Deneyler() {
  const { veri, hata, yukleniyor, tekrar } = useYukle(() => api.deneyler(), []);
  if (yukleniyor && !veri) return <Yukleniyor baslik="Deney sonuçları okunuyor…" />;
  if (hata) return <Hata metin={hata} tekrar={tekrar} />;
  if (!veri) return null;
  const sinir = "python -m src.olcum.deneyler --sinir 10";

  return (
    <>
      <div>
        <h1>AI deneyleri</h1>
        <p className="alt">
          Üç deney aynı test setiyle çalışır{veri.model ? ` (model: ${veri.model})` : ""}. Rakamlar results/ klasöründeki ölçüm dosyalarından gelir, elle yazılmaz.
        </p>
      </div>

      <Kart baslik="Deney 1 · GraphRAG ile vektör RAG" aciklama="Ortalama F1, soru türüne göre. Yüksek olan iyidir.">
        {veri.deney1.durum === "bekliyor" ? (
          <Bekliyor komut="python -m src.olcum.run" />
        ) : (
          <table>
            <thead>
              <tr>
                <th>Soru türü</th>
                <th>Soru</th>
                <th>GraphRAG</th>
                <th>Vektör RAG</th>
                <th>Fark</th>
              </tr>
            </thead>
            <tbody>
              {veri.deney1.satirlar.map((s) => (
                <tr key={s.tur}>
                  <td>{s.tur}</td>
                  <td>{s.soru}</td>
                  <td>{sayi(s.graphrag)}</td>
                  <td>{sayi(s.vektor)}</td>
                  <td className={s.fark >= 0 ? "iyi" : "kotu"}>
                    {s.fark >= 0 ? "+" : "−"}
                    {sayi(Math.abs(s.fark))}
                    {s.kazanc_yuzde != null && ` (${s.kazanc_yuzde >= 0 ? "+" : "−"}%${Math.abs(s.kazanc_yuzde).toLocaleString("tr-TR")})`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Kart>

      <Kart baslik="Deney 2 · Graf derinliği" aciklama="Cevap için graftan kaç adım uzaklığa bakılacağı (1, 2, 3).">
        {veri.deney2.durum === "bekliyor" ? (
          <Bekliyor komut={sinir} />
        ) : (
          <table>
            <thead>
              <tr>
                <th>Derinlik</th>
                <th>Soru</th>
                <th>F1</th>
                <th>Ortalama süre</th>
              </tr>
            </thead>
            <tbody>
              {veri.deney2.satirlar.map((s) => (
                <tr key={s.derinlik}>
                  <td>{s.derinlik}</td>
                  <td>{s.soru}</td>
                  <td>{sayi(s.f1)}</td>
                  <td>{s.ortalama_sn.toLocaleString("tr-TR", { maximumFractionDigits: 1 })} sn</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Kart>

      <Kart baslik="Deney 3 · Önbellek kapalı / açık" aciklama="Aynı soru iki kez sorulur. Önbellek açıksa ikinci sorgu modele gitmemelidir.">
        {veri.deney3.durum === "bekliyor" ? (
          <Bekliyor komut={sinir} />
        ) : (
          <table>
            <thead>
              <tr>
                <th>Durum</th>
                <th>Ortalama süre</th>
                <th>Model çağrısı</th>
              </tr>
            </thead>
            <tbody>
              {veri.deney3.satirlar.map((s) => (
                <tr key={s.durum}>
                  <td>{s.durum}</td>
                  <td>{s.ortalama_sn == null ? "—" : `${s.ortalama_sn.toLocaleString("tr-TR", { maximumFractionDigits: 2 })} sn`}</td>
                  <td>{s.model_cagrisi}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Kart>
    </>
  );
}
