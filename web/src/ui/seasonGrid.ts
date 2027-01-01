// Чиста логіка вибору сезону: діапазони по 40, перевірка номера, легенда позначок.

export type SeasonMark = "collection" | "new" | "watched" | "watching" | "auto" | "upcoming";

// Позначки в порядку легенди й назв клітинок: значок і напис.
export const MARKS: Record<SeasonMark, { glyph: string; label: string }> = {
  collection: { glyph: "▣", label: "У колекції" },
  new: { glyph: "✦", label: "Нові серії" },
  watched: { glyph: "✓", label: "Переглянуто" },
  watching: { glyph: "▶", label: "Дивлюся" },
  auto: { glyph: "●", label: "В автопошуку" },
  upcoming: { glyph: "◷", label: "Ще не вийшов" },
};

const ORDER = Object.keys(MARKS) as SeasonMark[];

export type SeasonRange = { index: number; from: number; to: number; label: string };

export type SeasonNumber = { ok: true; season: number } | { ok: false; message: string };

const PAGE = 40;

// Номер діапазону по 40 сезонів, до якого належить сезон.
export function rangeIndexOf(season: number): number {
  return Math.floor((season - 1) / PAGE);
}

// Діапазони для сітки: лише коли сезонів понад 40; порожніх діапазонів нема.
export function seasonRanges(seasons: number[]): SeasonRange[] {
  if (seasons.length <= PAGE) return [];
  const last = Math.max(...seasons);
  return [...new Set(seasons.map(rangeIndexOf))]
    .sort((a, b) => a - b)
    .map((index) => {
      const from = index * PAGE + 1;
      const to = Math.min(last, (index + 1) * PAGE);
      return { index, from, to, label: `${String(from)}–${String(to)}` };
    });
}

// Текст поля «№ сезону»: цілий номер сезону зі списку або пояснення, що не так.
export function parseSeasonNumber(text: string, seasons: number[]): SeasonNumber {
  const last = Math.max(0, ...seasons);
  const typed = text.trim();
  const season = /^\d+$/.test(typed) ? Number(typed) : 0;
  if (season < 1 || season > last) return { ok: false, message: `Введи номер сезону від 1 до ${String(last)}` };
  if (!seasons.includes(season)) return { ok: false, message: `Сезону ${String(season)} немає в колекції` };
  return { ok: true, season };
}

// Позначки для легенди: лише використані, у сталому порядку.
export function legendOf(marks: Record<number, SeasonMark[]>): SeasonMark[] {
  const used = new Set(Object.values(marks).flat());
  return ORDER.filter((mark) => used.has(mark));
}
