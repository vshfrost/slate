import { amount, gigabytes } from "./format";
import type { Facts, Row } from "./types";

// Слова екрана версій: мови, серії, характеристики файлу. Кожна мова — назва доріжки й субтитрів.
const NAMES: Record<string, [track: string, subtitles: string]> = {
  uk: ["українська", "українські"],
  en: ["англійська", "англійські"],
  ru: ["російська", "російські"],
  pl: ["польська", "польські"],
  de: ["німецька", "німецькі"],
  fr: ["французька", "французькі"],
  es: ["іспанська", "іспанські"],
  it: ["італійська", "італійські"],
  ja: ["японська", "японські"],
  ko: ["корейська", "корейські"],
  cs: ["чеська", "чеські"],
};
const ALIASES: Record<string, string> = { ukr: "uk", eng: "en", rus: "ru", pol: "pl", deu: "de", ger: "de", fra: "fr", fre: "fr", spa: "es", ita: "it", jpn: "ja", kor: "ko", ces: "cs", cze: "cs" };

const code = (raw: string) => {
  const low = raw.trim().toLowerCase();
  return ALIASES[low] ?? low;
};
const track = (raw: string) => NAMES[code(raw)]?.[0] ?? raw.toUpperCase();
const subtitle = (raw: string) => NAMES[code(raw)]?.[1] ?? raw.toUpperCase();
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

// «українська», «українська та англійська», «українська, англійська та російська».
export function joinNames(names: string[]): string {
  const last = names.at(-1);
  if (last === undefined) return "";
  return names.length === 1 ? last : `${names.slice(0, -1).join(", ")} та ${last}`;
}

export const languagesOf = (row: Row): string => (row.language_state === "unknown" ? "" : joinNames(row.languages.map(track)));

// Заголовок версії: якість і мови; мови невідомі — лише якість.
export function heading(row: Row): string {
  const languages = languagesOf(row);
  return languages === "" ? row.quality : `${row.quality} · ${languages}`;
}

// Назва рядка в списку: якість і джерело.
export const nameOf = (row: Row): string => (row.source === "" ? row.quality : `${row.quality} · ${row.source}`);

const series = (count: number) => {
  const tail = count % 100;
  if (tail > 10 && tail < 15) return "серій";
  if (count % 10 === 1) return "серія";
  return count % 10 >= 2 && count % 10 <= 4 ? "серії" : "серій";
};

// Повнота сезону: повний, неповний зі скількома серіями; фільм (`episodes` — null) нічого не пише.
export function completeness(row: Row): string | null {
  const episodes = row.episodes;
  if (episodes === null) return null;
  if (episodes.total !== null && episodes.have >= episodes.total) return `Повний сезон · ${String(episodes.total)} ${series(episodes.total)}`;
  if (episodes.total === null) return `Неповний сезон · ${String(episodes.have)} ${series(episodes.have)}`;
  return `Неповний сезон · ${String(episodes.have)} із ${String(episodes.total)} серій`;
}

const CHANNELS: Record<number, string> = { 1: "1.0", 2: "2.0", 6: "5.1", 8: "7.1" };

export const videoOf = (facts: Facts): string => {
  const video = facts.video;
  if (video === null) return "Невідомо";
  const size = video.width !== null && video.height !== null ? `${String(video.width)} × ${String(video.height)}` : null;
  return [video.codec, size, video.hdr].filter((part) => part !== null && part !== "").join(" · ") || "Невідомо";
};

export const audioOf = (facts: Facts): string =>
  facts.audio
    .map((one) => {
      const name = one.language === null ? "Мова невідома" : capital(track(one.language));
      const channels = one.channels === null ? null : (CHANNELS[one.channels] ?? `${String(one.channels)} кан.`);
      return channels === null ? name : `${name} ${channels}`;
    })
    .join(" · ") || "Немає";

export const subtitlesOf = (facts: Facts): string => {
  const names = [...new Set(facts.subtitles.map((one) => (one.language === null ? "Мова невідома" : capital(subtitle(one.language)))))];
  return names.join(" · ") || "Немає";
};

// Підпис інших версій: як дивитися й скільки це важить.
export const howOf = (action: "stream" | "download", row: Row): string => (action === "stream" ? "Перегляд без завантаження" : `Завантаження · ${gigabytes(row.size)}`);

// «Є 4K, але бракує 12 ГБ»: чому краща версія недоступна; якість бере з версії, якщо вона в списку.
export function betterText(better: { reason_code: "no_space" | "downloads_down" | "unread"; missing_bytes: number | null }, quality: string | null): string {
  const what = quality === null ? "Є краща версія" : `Є ${quality.split(" ")[0] ?? quality}`;
  if (better.reason_code === "no_space") return `${what}, але бракує ${better.missing_bytes === null ? "місця" : amount(better.missing_bytes)}`;
  if (better.reason_code === "downloads_down") return `${what}, але завантаження недоступне`;
  return `${what}, але файл не вдалося перевірити`;
}

// Адреса сторінки роздачі: лише http(s), інше (`javascript:`) посиланням не стає.
export function safeUrl(url: string | null): string | null {
  if (url === null) return null;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.href : null;
  } catch {
    return null;
  }
}
