import { useState } from "react";
import { useNavigate } from "react-router";

import { restartOf } from "./api";
import type { SearchView } from "./types";

const READY_MS = 30 * 60 * 1000; // стільки готовий результат сезону беремо повторно: сервер тримає пошук добу, але дані швидко старіють

// Готові результати сезонів, які людина вже бачила: запит, тайтл і сезон → id пошуку. Перемикання сезону назад не шукає наново.
const ready = new Map<string, { id: string; at: number }>();
const keyOf = (view: SearchView, season: number | null) => JSON.stringify([view.query, view.tmdb_id, season]);

// Видача дочекалась кінця перевірки: її id можна взяти знову, коли людина повернеться до цього сезону.
export function rememberReady(view: SearchView): void {
  if (view.chosen && view.kind === "tv" && view.season !== null) ready.set(keyOf(view, view.season), { id: view.id, at: Date.now() });
}

// «Повторити» і зміна сезону: той самий пошук наново (з іншим сезоном, якщо вказано) і перехід на нову видачу.
// Вона заміняє стару в історії, тож «Закрити» й «Назад» ведуть туди, звідки пошук відкрили.
// Сезон, результат якого вже готовий, нового пошуку не запускає: ведемо на його видачу.
export function useRestart(view: SearchView) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | undefined>();

  const restart = (season?: number) => {
    if (busy) return;
    const known = season === undefined ? undefined : ready.get(keyOf(view, season));
    if (known !== undefined && Date.now() - known.at < READY_MS && known.id !== view.id) {
      void navigate(`/search/${encodeURIComponent(known.id)}`, { replace: true });
      return;
    }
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
