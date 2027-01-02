import { useEffect, useState } from "react";

import { loadGenres } from "./api";
import { Button } from "./ui/Button";
import { Choice } from "./ui/Choice";
import { AVAILABILITIES, isNarrowed, KINDS, PERIODS, QUICKS, resetFilters, SORTS, type Filters, type Sort } from "./wallFilters";

type Genres = { kind: "loading" } | { kind: "failed" } | { kind: "ready"; names: string[] };

// Жанри колекції: питаємо, коли відкрито панель; збій можна повторити.
function useGenres(open: boolean): [Genres, () => void] {
  const [state, setState] = useState<Genres>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const wanted = open && state.kind !== "ready";
  useEffect(() => {
    if (!wanted) return;
    const controller = new AbortController();
    loadGenres(controller.signal).then(
      (names) => { setState({ kind: "ready", names }); },
      () => { if (!controller.signal.aborted) setState({ kind: "failed" }); },
    );
    return () => { controller.abort(); };
  }, [wanted, attempt]);
  return [state, () => { setState({ kind: "loading" }); setAttempt((n) => n + 1); }];
}

// Над сіткою: швидкі фільтри, «Фільтри» з тим, що застосовано, і порядок.
export function WallFilters({ filters, applied, open, onOpen, onChange }: {
  filters: Filters;
  applied: number;
  open: boolean;
  onOpen: (open: boolean) => void;
  onChange: (next: Filters) => void;
}) {
  // Вибране знімається повторним вибором.
  const [genres, retryGenres] = useGenres(open);
  const toggle = <K extends "kind" | "period" | "availability">(key: K, value: NonNullable<Filters[K]>) => {
    onChange({ ...filters, [key]: filters[key] === value ? null : value });
  };
  return (
    <div className="wall-filters">
      <div className="wall-bar">
        <div role="group" aria-label="Швидкі фільтри" className="wall-quick">
          {QUICKS.map(([value, name]) => (
            <Button key={value} aria-pressed={filters.quick === value} onClick={() => { onChange({ ...filters, quick: value }); }}>{name}</Button>
          ))}
        </div>
        <Button aria-expanded={open} aria-controls="wall-filter-panel" onClick={() => { onOpen(!open); }}>
          Фільтри
          {applied > 0 && <>{" "}<span className="wall-count">{applied}</span></>}
        </Button>
        <label className="wall-sort">
          <span>Порядок</span>
          <select className="field !w-auto" value={filters.sort} onChange={(event) => { onChange({ ...filters, sort: event.target.value as Sort }); }}>
            {SORTS.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
          </select>
        </label>
      </div>
      {open && (
        <section id="wall-filter-panel" aria-label="Фільтри" className="wall-panel">
          <Choice legend="Тип" options={KINDS} chosen={filters.kind === null ? [] : [filters.kind]} onToggle={(value) => { toggle("kind", value as NonNullable<Filters["kind"]>); }} />
          <Choice legend="Рік виходу" options={PERIODS} chosen={filters.period === null ? [] : [filters.period]} onToggle={(value) => { toggle("period", value as NonNullable<Filters["period"]>); }} />
          <Choice legend="Доступність" options={AVAILABILITIES} chosen={filters.availability === null ? [] : [filters.availability]} onToggle={(value) => { toggle("availability", value as NonNullable<Filters["availability"]>); }} />
          {genres.kind === "ready" && genres.names.length > 0 && (
            <Choice legend="Жанр" options={genres.names.map((name) => [name, name])} chosen={filters.genre === null ? [] : [filters.genre]}
              onToggle={(value) => { onChange({ ...filters, genre: filters.genre === value ? null : value }); }} />
          )}
          {genres.kind === "failed" && (
            <div role="alert" className="wall-genres-failed">
              <p>Не вдалося завантажити жанри.</p>
              <Button onClick={retryGenres}>Повторити</Button>
            </div>
          )}
          {isNarrowed(filters) && <Button className="wall-reset" onClick={() => { onChange(resetFilters(filters)); }}>Скинути</Button>}
        </section>
      )}
    </div>
  );
}
