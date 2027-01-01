import type { WallItem } from "./api";

export type WallStatus = { kind: "problem" | "downloading" | "new_episodes" | "new" | "watched" | "unavailable"; text: string };

// Один головний напис про стан тайтла. Порядок: збій → завантаження → нові серії → «Нове» → «Переглянуто» → «Недоступно».
// Знайдене, що чекає рішення (`found`), напису не має: тайтл просто веде на картку.
export function wallStatus(item: WallItem): WallStatus | null {
  if (item.problem !== null) return { kind: "problem", text: "Збій завантаження" };
  if (item.downloading !== null) return { kind: "downloading", text: `Завантажено ${String(Math.round(item.downloading))}%` };
  if (item.new_episodes) return { kind: "new_episodes", text: "Нові серії" };
  if (item.unopened) return { kind: "new", text: "Нове" };
  if (item.watched) return { kind: "watched", text: "Переглянуто" };
  if (!item.available && !item.found) return { kind: "unavailable", text: "Недоступно" };
  return null;
}

// «1 тайтл», «3 тайтли», «11 тайтлів».
export function titlesCount(count: number): string {
  const last = count % 10;
  const tens = count % 100;
  const word = last === 1 && tens !== 11 ? "тайтл" : last >= 2 && last <= 4 && (tens < 12 || tens > 14) ? "тайтли" : "тайтлів";
  return `${String(count)} ${word}`;
}

// Підпис під назвою: «2021 · Фільм»; чого нема — того не показуємо.
export function wallCaption(item: WallItem): string {
  const kind = item.kind === "movie" ? "Фільм" : item.kind === "tv" ? "Серіал" : null;
  return [item.year === null ? null : String(item.year), kind].filter((part) => part !== null).join(" · ");
}
