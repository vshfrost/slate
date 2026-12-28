import { useState } from "react";
import { useNavigate } from "react-router";

import { startSearch, type Pick } from "./api";

// Запускає пошук (за вибраним тайтлом чи за текстом) і веде на його адресу. Саме введення тексту сюди не потрапляє.
export function useStartSearch(onStarted: () => void) {
  const navigate = useNavigate();
  const [error, setError] = useState<string | undefined>();
  const [busy, setBusy] = useState(false);

  const start = (query: string, pick?: Pick) => {
    if (busy) return;
    setBusy(true);
    setError(undefined);
    startSearch(query, pick).then(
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
