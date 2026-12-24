import { useState } from "react";
import { useNavigate } from "react-router";

import { startSearch } from "./api";

// «Знайти в мережі»: запускає пошук і веде на його адресу. Саме введення тексту сюди не потрапляє.
export function useStartSearch(onStarted: () => void) {
  const navigate = useNavigate();
  const [error, setError] = useState<string | undefined>();
  const [busy, setBusy] = useState(false);

  const start = (query: string) => {
    if (busy) return;
    setBusy(true);
    setError(undefined);
    startSearch(query).then(
      (id) => {
        onStarted();
        void navigate(`/search/${encodeURIComponent(id)}`);
      },
      (failure: unknown) => {
        setBusy(false);
        setError(failure instanceof Error ? failure.message : "Не вдалося почати пошук");
      },
    );
  };
  return { start, busy, error };
}
