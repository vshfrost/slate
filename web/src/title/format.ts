import { gigabytes, mbps } from "../search/format";
import type { Subtitle, Track, Video } from "./types";

export const UNKNOWN = "невідомо";

const decimal = (value: number) => String(value).replace(".", ",");
const joined = (parts: (string | null)[]): string => parts.filter((part) => part !== null && part !== "").join(" · ") || UNKNOWN;

// Година:хвилини:секунди, як у журналі чату.
export function clock(seconds: number): string {
  const total = Math.round(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  return `${String(h)}:${String(m).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
}

// Швидкість скачування: байт/с у МБ/с (десяткових, як у qBittorrent).
export const transfer = (bytesPerSecond: number): string => `${decimal(Math.round(bytesPerSecond / 1e5) / 10)} МБ/с`;

export function remaining(seconds: number | null): string {
  if (seconds === null) return UNKNOWN;
  const minutes = Math.round(seconds / 60);
  if (minutes < 1) return "менше хвилини";
  if (minutes < 60) return `${String(minutes)} хв`;
  const rest = minutes % 60;
  return rest === 0 ? `${String(Math.floor(minutes / 60))} год` : `${String(Math.floor(minutes / 60))} год ${String(rest)} хв`;
}

const REMUX_LIVE: Record<string, string> = {
  waiting: "очікує черги",
  analyzing: "аналіз",
  remuxing: "триває",
  deferred: "відкладено",
  done: "готово",
  clean: "не потрібен",
  skipped: "пропущено: кілька відеофайлів",
  failed: "помилка",
};
export const remuxLive = (state: string | null): string => (state === null ? "ще не почався" : (REMUX_LIVE[state] ?? state));

export const megabits = (bps: number) => `${decimal(Math.round(bps / 1e5) / 10)} Мбіт/с`;
export const speed = mbps;
export const size = (bytes: number) => gigabytes(bytes);

export function video(v: Video | null): string {
  if (v === null) return UNKNOWN;
  const frame = v.width !== null && v.height !== null ? `${String(v.width)}×${String(v.height)}` : null;
  return joined([v.codec, frame, v.frame_rate === null ? null : `${decimal(v.frame_rate)} к/с`]);
}

// Кодек і роздільність без частоти кадрів: це головне про відео, решта — під «Докладніше».
export function videoMain(v: Video | null): string {
  if (v === null) return UNKNOWN;
  return joined([v.codec, v.width !== null && v.height !== null ? `${String(v.width)}×${String(v.height)}` : null]);
}
export const resolution = (v: Video | null): string => (v?.width != null && v.height != null ? `${String(v.width)}×${String(v.height)}` : UNKNOWN);
export const frameRate = (v: Video | null): string => (v?.frame_rate == null ? UNKNOWN : `${decimal(v.frame_rate)} к/с`);

// Мови доріжок: невідомо — файл не перевіряли, «немає» — перевірили й доріжок нема.
export function languages(tracks: { language: string | null }[] | null): string {
  if (tracks === null) return UNKNOWN;
  if (tracks.length === 0) return "немає";
  const names = [...new Set(tracks.map((t) => t.language).filter((name): name is string => name !== null && name !== ""))];
  return names.length === 0 ? UNKNOWN : names.join(", ");
}

// Тривалість фільму з TMDB: «2 год 35 хв».
export function runtime(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) return `${String(rest)} хв`;
  return rest === 0 ? `${String(hours)} год` : `${String(hours)} год ${String(rest)} хв`;
}

export function audio(t: Track): string {
  return joined([
    t.language,
    t.codec,
    t.channels === null ? null : `${String(t.channels)} кан.`,
    t.bitrate === null ? null : `${String(Math.floor(t.bitrate / 1000))} кбіт/с`,
    t.spatial,
    t.title,
  ]);
}

export const subtitle = (t: Subtitle): string => joined([t.language, t.format, t.title]);

const REMUX: Record<string, string> = {
  done: "готово",
  clean: "не потрібен",
  skipped: "пропущено: кілька відеофайлів",
  failed: "помилка",
};
export const remux = (result: string | null): string => (result === null ? UNKNOWN : (REMUX[result] ?? result));

const CHANNELS: Record<string, string> = { board: "Веб-борда", telegram: "Telegram", notificator: "Чат" };
export const channel = (name: string | null): string => (name === null ? UNKNOWN : (CHANNELS[name] ?? name));

// Дата й час у часовому поясі браузера, як у журналі чату: 03.01.2026 12:00.
export function moment(iso: string): string {
  const d = new Date(iso);
  const two = (n: number) => String(n).padStart(2, "0");
  return `${two(d.getDate())}.${two(d.getMonth() + 1)}.${String(d.getFullYear())} ${two(d.getHours())}:${two(d.getMinutes())}`;
}

// Лише дата у часовому поясі браузера: 02.03.2026.
export function day(iso: string): string {
  return moment(iso).slice(0, 10);
}

export function lastPlayed(played: { at: string; season: number | null; episode: number | null }): string {
  const when = `Переглянуто ${day(played.at)}`;
  if (played.season === null) return when;
  const episode = played.episode === null ? "" : `, серія ${String(played.episode)}`;
  return `${when} · сезон ${String(played.season)}${episode}`;
}

// Настінний час із відповіді кабінету («2026-03-29T09:00:00+03:00» → «29.03 о 09:00»): пояс уже врахував сервер.
export function checkTime(iso: string): string {
  const match = /^\d{4}-(\d\d)-(\d\d)T(\d\d:\d\d)/.exec(iso);
  return match === null ? iso : `${match[2] ?? ""}.${match[1] ?? ""} о ${match[3] ?? ""}`;
}
