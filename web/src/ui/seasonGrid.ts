// Чиста логіка вибору сезону: діапазони по 40, перевірка номера, легенда позначок.

export type SeasonMark = "collection" | "new" | "watched" | "watching" | "auto" | "upcoming";

export type SeasonRange = { index: number; from: number; to: number; label: string };

export type SeasonNumber = { ok: true; season: number } | { ok: false; message: string };

// Номер діапазону по 40 сезонів, до якого належить сезон.
export function rangeIndexOf(season: number): number {
  throw new Error(`не реалізовано: ${String(season)}`);
}

// Діапазони для сітки: лише коли сезонів понад 40; порожніх діапазонів нема.
export function seasonRanges(seasons: number[]): SeasonRange[] {
  throw new Error(`не реалізовано: ${String(seasons.length)}`);
}

// Текст поля «№ сезону»: цілий номер сезону зі списку або пояснення, що не так.
export function parseSeasonNumber(text: string, seasons: number[]): SeasonNumber {
  throw new Error(`не реалізовано: ${text} ${String(seasons.length)}`);
}

// Позначки для легенди: лише використані, у сталому порядку.
export function legendOf(marks: Record<number, SeasonMark[]>): SeasonMark[] {
  throw new Error(`не реалізовано: ${String(Object.keys(marks).length)}`);
}
