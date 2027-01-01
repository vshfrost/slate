import { useState } from "react";
import { useNavigate } from "react-router";

import { restartOf } from "./api";
import type { SearchView } from "./types";

// «Повторити» і зміна сезону: той самий пошук наново (з іншим сезоном, якщо вказано) і перехід на нову видачу.
// Вона заміняє стару в історії, тож «Закрити» й «Назад» ведуть туди, звідки пошук відкрили.
export function useRestart(view: SearchView) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | undefined>();

  const restart = (season?: number) => {
    if (busy) return;
    setBusy(true);
    setError(undefined);
    restartOf(view, season).then(
      (id) => { void navigate(`/search/${encodeURIComponent(id)}`, { replace: true }); },
      (failure: unknown) => {
        setBusy(false);
        setError(failure instanceof Error ? failure.message : "Не вдалося почати пошук");
      },
    );
  };
  return { restart, busy, error };
}
