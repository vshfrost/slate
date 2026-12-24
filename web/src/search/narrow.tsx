import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import type { FilterCode, Narrow } from "../api";

export const FILTERS: { code: FilterCode; label: string }[] = [
  { code: "tv", label: "На телевізорі" },
  { code: "all", label: "Усе додане" },
  { code: "series", label: "Серіали" },
  { code: "watched", label: "Переглянуте" },
  { code: "downloading", label: "Скачуються" },
];

const TYPING_PAUSE_MS = 250;

type Value = {
  query: string; // що в полі зараз
  setQuery: (query: string) => void;
  filter: FilterCode;
  setFilter: (filter: FilterCode) => void;
  applied: Narrow; // що вже діє на стіну: запит — після паузи в наборі
  reset: () => void;
  panelOpen: boolean; // вікно пошуку відкрите: власні дії стіни під ним зайві
  setPanelOpen: (open: boolean) => void;
};

const Context = createContext<Value | null>(null);

// Пошук і фільтр живуть над розділами: поле можна сховати, а стіна лишається звуженою.
export function NarrowProvider({ children }: { children: ReactNode }) {
  const [query, setQuery] = useState("");
  const [typed, setTyped] = useState("");
  const [filter, setFilter] = useState<FilterCode>("all");
  const [panelOpen, setPanelOpen] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => { setTyped(query.trim()); }, TYPING_PAUSE_MS);
    return () => { clearTimeout(timer); };
  }, [query]);

  // Один об'єкт, доки не змінився запит чи фільтр: від нього залежать запити стіни.
  const applied = useMemo<Narrow>(() => ({ q: typed, filter }), [typed, filter]);
  const value = useMemo<Value>(
    () => ({
      query,
      setQuery,
      filter,
      setFilter,
      applied,
      panelOpen,
      setPanelOpen,
      reset: () => {
        setQuery("");
        setTyped("");
        setFilter("all");
      },
    }),
    [query, filter, applied, panelOpen],
  );
  return <Context value={value}>{children}</Context>;
}

export function useNarrow(): Value {
  const value = useContext(Context);
  if (value === null) throw new Error("useNarrow поза NarrowProvider");
  return value;
}

export const isNarrowed = (narrow: Narrow) => narrow.q !== "" || narrow.filter !== "all";

// Те саме правило, що в API стіни: кожне слово запиту є в тексті, без урахування регістру.
export function matchesWords(text: string, query: string): boolean {
  const haystack = text.toLowerCase();
  return query.toLowerCase().split(/\s+/).filter(Boolean).every((word) => haystack.includes(word));
}
