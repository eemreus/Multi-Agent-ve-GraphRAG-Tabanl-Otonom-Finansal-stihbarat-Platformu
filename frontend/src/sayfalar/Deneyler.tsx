import type { ReactNode } from "react";

import { api } from "../api";
import { CubukGrafik, RENKLER, YatayCubuk, YigmaCubuk } from "../bilesenler/Grafik";
import { Hata, Yukleniyor, sayi } from "../bilesenler/ortak";
import type { HataAnalizi } from "../tipler";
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

function HataAnaliziKarti({ h }: { h: HataAnalizi | null }) {
  if (!h) {
    return (
      <Kart baslik="Hata analizi · 40 sorunun dökümü" aciklama="Yanlış cevapların sebebi: doğru sayfaya ulaşılamadı mı, ulaşıp yanlış mı yazıldı?">
        <Bekliyor komut="python -m src.olcum.hata_analizi --json" />
      </Kart>
    );
  }
  const g = h.gruplar;
  return (
    <Kart
      baslik="Hata analizi · 40 sorunun dökümü"
      aciklama="Yanlış cevapların sebebi: doğru sayfaya ulaşılamadı mı (erişim), ulaşıp yanlış mı yazıldı (üretim)?"
    >
      <YigmaCubuk
        baslik={`GraphRAG cevaplarının dağılımı (${h.n} soru)`}
        parcalar={[
          { ad: "Doğru", deger: g.dogru, renk: RENKLER.yesil },
          { ad: "Kısmen doğru", deger: g.kismi, renk: RENKLER.vektor },
          { ad: "Yanlış · doğru sayfa atıfta yok (erişim sorunu)", deger: g.sayfa_yok, renk: RENKLER.kirmizi },
          { ad: "Yanlış · doğru sayfa atıfta var (üretim sorunu)", deger: g.sayfa_var_yanlis, renk: RENKLER.gri },
        ]}
      />
      <div className="grafik-ikili">
        <YatayCubuk
          baslik="Doğru kaynak sayfaya ulaşan soru sayısı"
          ust={h.n}
          satirlar={[
            { ad: "Vektör RAG (ilk 3 parça)", deger: h.sayfa_vektor, renk: RENKLER.vektor },
            { ad: "GraphRAG (atıflarda)", deger: h.sayfa_graf, renk: RENKLER.graf },
          ]}
        />
        <YatayCubuk
          baslik="Soru bazında kim daha iyi (F1 farkı > 0,05)"
          ust={h.n}
          satirlar={[
            { ad: "GraphRAG", deger: h.graf_kazandi, renk: RENKLER.graf },
            { ad: "Vektör RAG", deger: h.vektor_kazandi, renk: RENKLER.vektor },
            { ad: "Eşit", deger: h.esit, renk: RENKLER.gri },
          ]}
        />
      </div>
      <CubukGrafik
        baslik="Her sorunun F1 değeri (S: Sıla’nın soruları, K: Emre’nin soruları)"
        dar
        etiketler={h.sorular.map((s) => s.id)}
        seriler={[
          { ad: "GraphRAG", renk: RENKLER.graf, degerler: h.sorular.map((s) => s.f1_graf) },
          { ad: "Vektör RAG", renk: RENKLER.vektor, degerler: h.sorular.map((s) => s.f1_vektor) },
        ]}
        ust={1}
        yukseklik={200}
      />
    </Kart>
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
          <>
          <CubukGrafik
            baslik="Soru türüne göre ortalama F1"
            etiketler={veri.deney1.satirlar.map((s) => s.tur)}
            seriler={[
              { ad: "GraphRAG", renk: RENKLER.graf, degerler: veri.deney1.satirlar.map((s) => s.graphrag) },
              { ad: "Vektör RAG", renk: RENKLER.vektor, degerler: veri.deney1.satirlar.map((s) => s.vektor) },
            ]}
            ust={1}
          />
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
          </>
        )}
      </Kart>

      <Kart baslik="Deney 2 · Graf derinliği" aciklama="Cevap için graftan kaç adım uzaklığa bakılacağı (1, 2, 3).">
        {veri.deney2.durum === "bekliyor" ? (
          <Bekliyor komut={sinir} />
        ) : (
          <>
          <div className="grafik-ikili">
            <CubukGrafik
              baslik="Derinliğe göre ortalama F1"
              etiketler={veri.deney2.satirlar.map((s) => `Derinlik ${s.derinlik}`)}
              seriler={[{ ad: "F1", renk: RENKLER.graf, degerler: veri.deney2.satirlar.map((s) => s.f1) }]}
              ust={1}
            />
            <CubukGrafik
              baslik="Derinliğe göre ortalama süre (sn)"
              etiketler={veri.deney2.satirlar.map((s) => `Derinlik ${s.derinlik}`)}
              seriler={[{ ad: "Süre", renk: RENKLER.vektor, degerler: veri.deney2.satirlar.map((s) => s.ortalama_sn) }]}
              ondalik={1}
              birim=" sn"
            />
          </div>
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
          </>
        )}
      </Kart>

      <Kart baslik="Deney 3 · Önbellek kapalı / açık" aciklama="Aynı soru iki kez sorulur. Önbellek açıksa ikinci sorgu modele gitmemelidir.">
        {veri.deney3.durum === "bekliyor" ? (
          <Bekliyor komut={sinir} />
        ) : (
          <>
          <div className="grafik-ikili">
            <CubukGrafik
              baslik="Ortalama süre (sn)"
              etiketler={veri.deney3.satirlar.map((s) => s.durum.replace(" (ikinci sorgu)", ""))}
              seriler={[{ ad: "Süre", renk: RENKLER.vektor, degerler: veri.deney3.satirlar.map((s) => s.ortalama_sn) }]}
              ondalik={1}
              birim=" sn"
            />
            <CubukGrafik
              baslik="Modele giden çağrı sayısı"
              etiketler={veri.deney3.satirlar.map((s) => s.durum.replace(" (ikinci sorgu)", ""))}
              seriler={[{ ad: "Çağrı", renk: RENKLER.graf, degerler: veri.deney3.satirlar.map((s) => s.model_cagrisi) }]}
              ondalik={0}
            />
          </div>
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
          </>
        )}
      </Kart>

      <HataAnaliziKarti h={veri.hata_analizi ?? null} />
    </>
  );
}
