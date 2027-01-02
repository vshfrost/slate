import { isClock } from "./schedule";
import type { FieldError, SaveBody } from "./settingsApi";
import type { SettingsData } from "./types";

// Чернетка налаштувань: усі розділи правлять одну, зберігається вона одним запитом.
export type Draft = {
  enabled: string[]; // ввімкнені трекери; порожній і незмінний, поки Prowlarr мовчить
  wait: string[];
  series: string[];
  timezone: string;
  remux: boolean;
  dv: boolean;
  // Ліміт і бітрейт — текст поля: що вписано, те й перевіряється.
  limit: string;
  tvDv: boolean;
  mbps: string;
  languages: string[];
  quality: string;
  screeners: boolean;
};

// Розділи налаштувань у порядку бічного меню; адреса розділу — `/settings/<назва>`. Окремо стоїть «Стан системи».
export const SECTIONS = ["languages", "quality", "limits", "schedule", "trackers", "services"] as const;
export type Section = (typeof SECTIONS)[number];
export const STATUS = "status";
// «Акаунти» стоять окремо над нумерованим списком і налаштувань не потребують.
export const ACCOUNTS = "accounts";
export type Page = Section | typeof STATUS | typeof ACCOUNTS;
export const isPage = (name: string | undefined): name is Page => name === STATUS || name === ACCOUNTS || SECTIONS.some((one) => one === name);

export const TITLES: Record<Page, string> = {
  languages: "Мови пошуку",
  quality: "Якість відтворення",
  limits: "Ліміти завантажень",
  schedule: "Розклад перевірок",
  trackers: "Трекери",
  services: "Сервіси",
  status: "Стан системи",
  accounts: "Акаунти",
};
export const addressOf = (page: Page): string => `/settings/${page}`;

// Місця біля полів: `wait.<n>` і `series.<n>` — час за номером, `wait` і `series` — вся група.
export type Errors = Record<string, string>;

export const NO_TRACKER = "Залиште ввімкненим хоча б один трекер.";
export const NO_LANGUAGE = "Залиште хоча б одну мову.";
export const NOT_TIME = "Вкажіть час у форматі ГГ:ХХ, 24 години, наприклад 18:30.";
export const SAME_TIMES = "Часи не мають повторюватися.";
export const NOT_LIMIT = "Вкажіть ціле число гігабайт більше нуля.";
export const NOT_MBPS = "Вкажіть ціле число Мбіт/с більше нуля.";
export const NOT_SAVED = "Не вдалося зберегти. Спробуйте ще раз.";
export const CHANGED = "Налаштування щойно змінив хтось інший. Ваші зміни не втрачено: перевірте їх і збережіть ще раз.";

// Ціле число більше нуля: без знака, дробу й нулів попереду.
const WHOLE = /^[1-9]\d*$/;

export function draftOf({ settings, trackers }: SettingsData): Draft {
  return {
    enabled: (trackers ?? []).filter((name) => !settings.disabled_trackers.some((off) => off.toLowerCase() === name.toLowerCase())),
    wait: settings.wait_times,
    series: settings.series_times,
    timezone: settings.timezone,
    remux: settings.remux,
    // Без ремуксу перетворення Dolby Vision недоступне, тож і не вважається увімкненим.
    dv: settings.remux && settings.remux_dv,
    limit: String(settings.download_limit_gb),
    tvDv: settings.tv_dolby_vision,
    mbps: String(settings.tv_max_mbps),
    languages: settings.languages,
    quality: settings.min_quality,
    screeners: settings.screeners,
  };
}

export const isDirty = (draft: Draft, data: SettingsData): boolean => JSON.stringify(draft) !== JSON.stringify(draftOf(data));

function timeErrors(times: string[], key: "wait" | "series"): Errors {
  const errors: Errors = {};
  times.forEach((time, index) => {
    if (!isClock(time)) errors[`${key}.${String(index)}`] = NOT_TIME;
    else if (times.indexOf(time) !== index) errors[`${key}.${String(index)}`] = SAME_TIMES;
  });
  return errors;
}

// Те саме перевіряє сервер; тут — щоб пояснення з'явилося біля поля без запиту.
export function mistakes(draft: Draft, known: boolean): Errors {
  const errors: Errors = { ...timeErrors(draft.wait, "wait"), ...timeErrors(draft.series, "series") };
  if (known && draft.enabled.length === 0) errors["trackers"] = NO_TRACKER;
  if (draft.languages.length === 0) errors["languages"] = NO_LANGUAGE;
  if (!WHOLE.test(draft.limit.trim())) errors["limit"] = NOT_LIMIT;
  if (!WHOLE.test(draft.mbps.trim())) errors["mbps"] = NOT_MBPS;
  return errors;
}

export function sectionOf(key: string): Section {
  if (key.startsWith("wait") || key.startsWith("series") || key === "timezone") return "schedule";
  if (key === "trackers") return "trackers";
  if (key === "limit") return "limits";
  if (key === "mbps" || key === "dv" || key === "quality") return "quality";
  return "languages";
}

const SERVER_KEYS: Record<string, string> = {
  disabled_trackers: "trackers",
  wait_times: "wait",
  series_times: "series",
  timezone: "timezone",
  download_limit_gb: "limit",
  tv_max_mbps: "mbps",
  languages: "languages",
  min_quality: "quality",
  remux: "dv",
  remux_dv: "dv",
};

// Відмова сервера: текст біля поля, а те, що не прив'язане до поля, — окремим повідомленням.
export function fromServer(refusals: FieldError[]): { errors: Errors; notice: string | null } {
  const errors: Errors = {};
  let notice: string | null = null;
  for (const { field, message } of refusals) {
    const key = SERVER_KEYS[field];
    if (key === undefined) notice = message;
    else errors[key] = message;
  }
  return { errors, notice: notice ?? (refusals.length === 0 ? NOT_SAVED : null) };
}

export function toBody(draft: Draft, data: SettingsData): SaveBody {
  return {
    revision: data.revision,
    ...(data.trackers === null ? {} : { disabled_trackers: data.trackers.filter((name) => !draft.enabled.includes(name)) }),
    wait_times: draft.wait,
    series_times: draft.series,
    timezone: draft.timezone,
    remux: draft.remux,
    remux_dv: draft.remux && draft.dv,
    download_limit_gb: Number(draft.limit.trim()),
    tv_dolby_vision: draft.tvDv,
    tv_max_mbps: Number(draft.mbps.trim()),
    languages: draft.languages,
    min_quality: draft.quality,
    screeners: draft.screeners,
  };
}

// Налаштування змінили деінде: що людина правила, лишається її, решта — нове з сервера.
export function merge(draft: Draft, was: SettingsData, now: SettingsData): Draft {
  const before = draftOf(was);
  const fresh = draftOf(now);
  const out: Record<string, unknown> = {};
  for (const key of Object.keys(draft) as (keyof Draft)[]) {
    out[key] = JSON.stringify(draft[key]) === JSON.stringify(before[key]) ? fresh[key] : draft[key];
  }
  return out as Draft;
}
