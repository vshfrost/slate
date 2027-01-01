import { Button } from "./ui/Button";
import { Choice } from "./ui/Choice";
import { AVAILABILITIES, isNarrowed, KINDS, PERIODS, QUICKS, resetFilters, SORTS, type Filters, type Sort } from "./wallFilters";

// Над сіткою: швидкі фільтри, «Фільтри» з тим, що застосовано, і порядок.
export function WallFilters({ filters, applied, open, onOpen, onChange }: {
  filters: Filters;
  applied: number;
  open: boolean;
  onOpen: (open: boolean) => void;
  onChange: (next: Filters) => void;
}) {
  // Вибране знімається повторним вибором.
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
          {isNarrowed(filters) && <Button className="wall-reset" onClick={() => { onChange(resetFilters(filters)); }}>Скинути</Button>}
        </section>
      )}
    </div>
  );
}
