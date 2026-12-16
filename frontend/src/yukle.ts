import { useCallback, useEffect, useRef, useState } from "react";

import { ApiHatasi } from "./api";

export interface YuklemeDurumu<T> {
  veri: T | null;
  hata: string | null;
  yukleniyor: boolean;
  tekrar: () => void;
}

// fn her bağımlılık değişiminde çağrılır; eski isteğin cevabı yenisinin üstüne yazılmaz.
export function useYukle<T>(fn: () => Promise<T>, bagimlilik: unknown[]): YuklemeDurumu<T> {
  const [veri, setVeri] = useState<T | null>(null);
  const [hata, setHata] = useState<string | null>(null);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [sayac, setSayac] = useState(0);
  const sira = useRef(0);

  useEffect(() => {
    const benim = ++sira.current;
    setYukleniyor(true);
    setHata(null);
    fn()
      .then((v) => {
        if (benim === sira.current) setVeri(v);
      })
      .catch((e: unknown) => {
        if (benim === sira.current) setHata(e instanceof ApiHatasi ? e.message : "Beklenmeyen hata.");
      })
      .finally(() => {
        if (benim === sira.current) setYukleniyor(false);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...bagimlilik, sayac]);

  const tekrar = useCallback(() => setSayac((s) => s + 1), []);
  return { veri, hata, yukleniyor, tekrar };
}
