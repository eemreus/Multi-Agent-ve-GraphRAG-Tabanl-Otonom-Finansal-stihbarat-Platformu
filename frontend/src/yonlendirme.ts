import { useEffect, useState } from "react";

// Küçük hash yönlendirici: #/arastirmalar, #/yeni, #/arastirma/<id>, #/graf, #/deneyler, #/sistem
function oku(): string[] {
  return window.location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
}

export function useRota(): string[] {
  const [rota, setRota] = useState<string[]>(oku);
  useEffect(() => {
    const dinle = () => setRota(oku());
    window.addEventListener("hashchange", dinle);
    return () => window.removeEventListener("hashchange", dinle);
  }, []);
  return rota;
}

export function git(yol: string): void {
  window.location.hash = "/" + yol.replace(/^\/+/, "");
}
