import type { SeasonRow } from "./types";

// Що робити, коли вибрано серіал: відкрити версії сезону, пояснити межі, запропонувати автопошук чи показати сітку.
export type Outcome =
  | { kind: "open"; season: number | null } // `null` — сезонів каталог не знає: шукаємо всі
  | { kind: "range"; season: number; last: number }
  | { kind: "upcoming"; season: number; waiting: boolean }
  | { kind: "grid"; current: number };

// Сезон із сітки чи запиту: ще не вийшов → автопошук, інакше версії.
export function outcomeOf(rows: SeasonRow[], season: number): Outcome {
  const row = rows.find((one) => one.season === season);
  return row?.upcoming === true ? { kind: "upcoming", season, waiting: row.in_waitlist } : { kind: "open", season };
}

// `named` — номер у запиті, він важливіший за `remembered` — сезон, який людина вибрала вручну для цього запиту й серіалу.
export function decideSeason(rows: SeasonRow[], named: number | null, remembered: number | null): Outcome {
  const last = Math.max(0, ...rows.map((row) => row.season));
  if (last === 0) return { kind: "open", season: null };
  if (named !== null) return rows.some((row) => row.season === named) ? outcomeOf(rows, named) : { kind: "range", season: named, last };
  if (remembered !== null && rows.some((row) => row.season === remembered)) return outcomeOf(rows, remembered);
  return { kind: "grid", current: last };
}

const KEY = "slate.search.season";

const pair = (text: string, tmdbId: number) => `${text}\n${String(tmdbId)}`;

// Вручну вибраний сезон памʼятається для пари «запит і серіал» до закриття вкладки.
export function rememberedSeason(text: string, tmdbId: number): number | null {
  const saved = JSON.parse(sessionStorage.getItem(KEY) ?? "{}") as Record<string, number>;
  return saved[pair(text, tmdbId)] ?? null;
}

export function rememberSeason(text: string, tmdbId: number, season: number): void {
  const saved = JSON.parse(sessionStorage.getItem(KEY) ?? "{}") as Record<string, number>;
  saved[pair(text, tmdbId)] = season;
  sessionStorage.setItem(KEY, JSON.stringify(saved));
}
