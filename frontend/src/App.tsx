import { useState } from "react";

import { anahtarOku } from "./api";
import { Yerlesim } from "./bilesenler/Yerlesim";
import { Arastirmalarim } from "./sayfalar/Arastirmalarim";
import { Cevap } from "./sayfalar/Cevap";
import { Deneyler } from "./sayfalar/Deneyler";
import { Giris } from "./sayfalar/Giris";
import { Graf } from "./sayfalar/Graf";
import { Sistem } from "./sayfalar/Sistem";
import { YeniSoru } from "./sayfalar/YeniSoru";
import { git, useRota } from "./yonlendirme";

export default function App() {
  const rota = useRota();
  const [girisVar, setGirisVar] = useState(() => anahtarOku() !== null);

  if (!girisVar) {
    return <Giris girildi={() => setGirisVar(true)} />;
  }

  let sayfa;
  switch (rota[0]) {
    case "yeni":
      sayfa = <YeniSoru />;
      break;
    case "arastirma":
      sayfa = rota[1] ? <Cevap key={rota[1]} id={rota[1]} /> : null;
      if (!rota[1]) git("arastirmalar");
      break;
    case "graf":
      sayfa = <Graf />;
      break;
    case "deneyler":
      sayfa = <Deneyler />;
      break;
    case "sistem":
      sayfa = <Sistem />;
      break;
    case "arastirmalar":
      sayfa = <Arastirmalarim />;
      break;
    default:
      sayfa = null;
      git("arastirmalar");
  }
  return (
    <Yerlesim rota={rota} cikis={() => setGirisVar(false)}>
      {sayfa}
    </Yerlesim>
  );
}
