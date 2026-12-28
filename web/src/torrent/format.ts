import type { TorrentWork } from "./types";

const comma = (value: number) => String(Math.round(value * 10) / 10).replace(".", ",");

// Розмір файлу: «26 ГБ», «10 МБ», «3 КБ».
export function fileSize(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${comma(bytes / 1024 ** 3)} ГБ`;
  if (bytes >= 1024 ** 2) return `${comma(bytes / 1024 ** 2)} МБ`;
  return `${comma(bytes / 1024)} КБ`;
}

export const named = (work: TorrentWork) => (work.year === null ? work.title : `${work.title} (${String(work.year)})`);

// Швидкість для екрана файлу: «96 Мбіт/с»; не виміряно — «Немає даних».
export const speed = (mbps: number | null) => (mbps === null ? "Немає даних" : `${comma(mbps)} Мбіт/с`);
