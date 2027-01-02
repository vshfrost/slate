import { useEffect, useId, useRef, useState, type SubmitEvent, type KeyboardEvent } from "react";

import { Icon } from "../icons/Icon";
import { Button } from "./Button";
import { legendOf, MARKS, parseSeasonNumber, rangeIndexOf, seasonRanges, type SeasonMark } from "./seasonGrid";

// З цього числа сезонів є поле «№ сезону».
const JUMP_FROM = 11;

// Клавіші сітки: на який за порядком сезон іти з `index` (усього `count`, у рядку `columns`).
const STEP: Partial<Record<string, (index: number, count: number, columns: number) => number>> = {
  ArrowLeft: (index) => Math.max(0, index - 1),
  ArrowRight: (index, count) => Math.min(count - 1, index + 1),
  ArrowUp: (index, _count, columns) => Math.max(0, index - columns),
  ArrowDown: (index, count, columns) => (index + columns < count ? index + columns : index),
  Home: () => 0,
  End: (_index, count) => count - 1,
};

const cellName = (season: number, marks: SeasonMark[]) => [`Сезон ${String(season)}`, ...marks.map((mark) => MARKS[mark].label)].join(" · ");

// Вибір сезону: рядок «‹ Сезон N ›», який розгортається в сітку на місці. Сезони (за зростанням), позначки й вибір приходять
// ззовні, сам компонент нічого не завантажує. Сітка: стрілки, Home, End, Enter; Esc згортає її й не йде далі.
export function SeasonPicker({ seasons, current, marks = {}, open: startOpen = false, onPick }: {
  seasons: number[];
  current: number;
  marks?: Record<number, SeasonMark[]>;
  open?: boolean; // сітка розгорнута від початку
  onPick: (season: number) => void;
}) {
  const [expanded, setExpanded] = useState(startOpen);
  const [focus, setFocus] = useState(current);
  const [range, setRange] = useState(rangeIndexOf(current));
  const [error, setError] = useState("");
  const toggle = useRef<HTMLButtonElement>(null);
  const grid = useRef<HTMLDivElement>(null);
  const gridId = useId();

  const at = seasons.indexOf(current);
  const ranges = seasonRanges(seasons);
  const shown = ranges.length === 0 ? seasons : seasons.filter((season) => rangeIndexOf(season) === range);
  // Один стоп Tab на сітку: сезон з фокусом, а коли його не видно в цьому діапазоні — перший видимий.
  const stop = shown.includes(focus) ? focus : shown[0];

  // Фокус іде за `focus`, коли сітка розгорнута: на розгортанні, на стрілках, Home й End.
  useEffect(() => {
    if (expanded) grid.current?.querySelector<HTMLElement>(`[data-season="${String(focus)}"]`)?.focus();
  }, [expanded, focus]);

  const open = () => {
    setFocus(current);
    setRange(rangeIndexOf(current));
    setError("");
    setExpanded(true);
  };
  const close = () => {
    setExpanded(false);
    toggle.current?.focus();
  };
  const choose = (season: number) => {
    onPick(season);
    close();
  };
  const move = (season: number) => {
    setRange(rangeIndexOf(season));
    setFocus(season);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape" && expanded) {
      event.preventDefault();
      event.stopPropagation();
      close();
      return;
    }
    const cell = event.target instanceof HTMLElement ? event.target.dataset["season"] : undefined;
    if (cell === undefined || !(event.key in STEP)) return;
    const index = seasons.indexOf(Number(cell));
    const columns = grid.current === null ? 1 : getComputedStyle(grid.current).gridTemplateColumns.split(" ").length;
    event.preventDefault();
    event.stopPropagation();
    const target = STEP[event.key]?.(index, seasons.length, columns);
    if (target !== undefined) move(seasons[target] ?? Number(cell));
  };

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const field = event.currentTarget.elements.namedItem("season") as HTMLInputElement;
    const result = parseSeasonNumber(field.value, seasons);
    if (result.ok) choose(result.season);
    else {
      setError(result.message);
      field.select();
    }
  };

  const last = seasons[seasons.length - 1] ?? current;
  const legend = legendOf(marks);

  return (
    <div role="group" aria-label="Сезони" className="season-picker" onKeyDown={onKeyDown}>
      <div className="season-bar">
        <Button className="title-key" aria-label="Попередній сезон" disabled={at <= 0} onClick={() => { onPick(seasons[at - 1] ?? current); }}>‹</Button>
        <Button ref={toggle} className="season-toggle tabular-nums" aria-expanded={expanded} aria-controls={gridId} onClick={expanded ? close : open}>
          Сезон {current}
          <Icon name="caret-right" size={18} className={expanded ? "season-caret season-caret-open" : "season-caret"} />
        </Button>
        <Button className="title-key" aria-label="Наступний сезон" disabled={at < 0 || at >= seasons.length - 1} onClick={() => { onPick(seasons[at + 1] ?? current); }}>›</Button>
      </div>
      {expanded && (
        <div id={gridId} className="season-panel">
          {seasons.length >= JUMP_FROM && (
            <form className="season-jump" onSubmit={submit}>
              <input
                name="season"
                className="season-input"
                placeholder="№ сезону"
                inputMode="numeric"
                maxLength={3}
                autoComplete="off"
                aria-label={`Номер сезону від 1 до ${String(last)}`}
                aria-invalid={error !== ""}
                onChange={() => { setError(""); }}
              />
              <Button type="submit" className="title-key" aria-label="Перейти до сезону">→</Button>
              <div role="alert" className="season-error">{error}</div>
            </form>
          )}
          {ranges.length > 0 && (
            <div role="group" aria-label="Діапазони сезонів" className="season-ranges">
              {ranges.map((one) => (
                <Button key={one.index} aria-pressed={one.index === range} onClick={() => { setRange(one.index); }}>{one.label}</Button>
              ))}
            </div>
          )}
          <div ref={grid} className="season-grid">
            {shown.map((season) => {
              const own = marks[season] ?? [];
              const name = cellName(season, own);
              return (
                <Button
                  key={season}
                  data-season={season}
                  className="season-cell tabular-nums"
                  aria-pressed={season === current}
                  aria-label={name}
                  title={name}
                  data-marks={own.map((mark) => MARKS[mark].glyph).join("")}
                  tabIndex={season === stop ? 0 : -1}
                  onFocus={() => { setFocus(season); }}
                  onClick={() => { choose(season); }}
                >
                  {String(season).padStart(2, "0")}
                </Button>
              );
            })}
          </div>
          {legend.length > 0 && (
            <ul aria-label="Позначки" className="season-legend">
              {legend.map((mark) => (
                <li key={mark}><span aria-hidden="true">{MARKS[mark].glyph}</span> {MARKS[mark].label}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
