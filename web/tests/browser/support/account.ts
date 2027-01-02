import type { BrowserContext, Locator, Page } from "@playwright/test";

import type { SaveBody } from "../../../src/account/settingsApi";
import type { Account, ServiceStatus, Settings, SettingsData } from "../../../src/account/types";
import { recordFetches } from "./page";
import { expect, mockGet, type Reply } from "./test";

// Помічники кабінету: налаштування, доступи до сервісів, вкладки.

export const SETTINGS: Settings = {
  disabled_trackers: ["Rutracker"],
  wait_times: ["09:00", "18:00"],
  series_times: ["08:00", "21:15"],
  timezone: "Europe/Warsaw",
  remux: true,
  remux_dv: false,
  download_limit_gb: 70,
  tv_dolby_vision: true,
  tv_max_mbps: 150,
  languages: ["uk", "ru"],
  min_quality: "1080p",
  screeners: false,
};

const GB = 1024 ** 3;

export const STATUSES: ServiceStatus[] = [
  { id: "jellyfin", name: "Jellyfin", state: "ok", label: "працює", advice: null },
  { id: "torrserver", name: "TorrServer", state: "ok", label: "працює", advice: null },
  { id: "prowlarr", name: "Prowlarr", state: "ok", label: "працює", advice: null },
  { id: "qbittorrent", name: "qBittorrent", state: "ok", label: "працює", advice: null },
  { id: "telegram", name: "Telegram", state: "ok", label: "працює", advice: null },
];

// Стани сервісів з одним зміненим: `withStatus("jellyfin", { state: "down", label: "не відповідає", advice: "…" })`.
export const withStatus = (id: string, patch: Partial<ServiceStatus>): ServiceStatus[] =>
  STATUSES.map((status) => (status.id === id ? { ...status, ...patch } : status));

export const account = (patch: Partial<Account> = {}): Account => ({
  version: "1.4.2",
  services: [
    { id: "jellyfin", name: "Jellyfin", description: "Дивитися фільми та серіали, вибирати озвучення й субтитри.", url: "http://jellyfin.test:8096/" },
    { id: "torrserver", name: "TorrServer", description: "Перевіряти активні стріми й підготовку відео до перегляду.", url: "http://torrserver.test:8090/" },
  ],
  prowlarr: { available: true, command: null },
  qbittorrent: { available: true, command: null },
  disk: { used_bytes: 20 * GB, limit_bytes: 70 * GB, free_bytes: 500 * GB, available_bytes: 50 * GB },
  telegram: { connected: true, group: "Кіно на двох", bot: { name: "Кадрик", username: "kadr_bot" }, command: null },
  settings: SETTINGS,
  statuses: STATUSES,
  next_checks: { waitlist: "2026-03-29T09:00:00+03:00", series: "2026-03-29T21:15:00+03:00" },
  problems: [],
  ...patch,
});

export const mockAccount = (page: Page, patch: Partial<Account> = {}): Promise<void> =>
  mockGet(page, "/board/account", { json: account(patch) });

// Підпис і значення поруч: `<dt>Підпис</dt><dd>значення</dd>`.
export const fact = (page: Page, label: string): Locator => page.locator(`dt:text-is("${label}") + dd`);

export const settingsForm = (patch: Partial<SettingsData> = {}): SettingsData => ({
  revision: "r1",
  settings: SETTINGS,
  trackers: ["Rutracker", "Toloka", "Кінохвиля"],
  ...patch,
});

export type Answer = { status?: number; json?: unknown };

// `reads` — відповіді на читання форми по черзі (остання повторюється), `saves` — на збереження.
// Повертає тіла запитів збереження по порядку.
export async function mockSettings(page: Page, { reads = [{ json: settingsForm() }], saves = [] }: { reads?: Answer[]; saves?: Answer[] } = {}): Promise<SaveBody[]> {
  const sent: SaveBody[] = [];
  const saving = [...saves];
  let read = 0;
  await page.route(
    (url) => url.pathname === "/board/settings",
    (route) => {
      const method = route.request().method();
      if (method === "GET") {
        const answer = reads[Math.min(read, reads.length - 1)];
        read += 1;
        return route.fulfill(answer);
      }
      if (method === "PUT") {
        sent.push(route.request().postDataJSON() as SaveBody);
        return route.fulfill(saving.shift() ?? { json: settingsForm() });
      }
      return route.fallback();
    },
  );
  return sent;
}

// Відповідь, яку тест віддає лише тоді, коли сам скаже.
export function heldAnswer(answer: Answer): { reply: Promise<Answer>; release: () => void } {
  let release: () => void = () => undefined;
  const reply = new Promise<Answer>((resolve) => {
    release = () => {
      resolve(answer);
    };
  });
  return { reply, release };
}

// API доступу до сервісу: `POST` віддає адресу вкладки, `PUT` — сигнал, `DELETE` — закриття.
export async function mockAccess(page: Page, path: string, url: string, answers: { post?: Answer | Promise<Answer>; put?: Answer } = {}): Promise<void> {
  await page.route(
    (address) => address.pathname === path,
    async (route) => {
      const method = route.request().method();
      if (method === "POST") return route.fulfill((await answers.post) ?? { json: { url } });
      if (method === "PUT") return route.fulfill(answers.put ?? { status: 204 });
      if (method === "DELETE") return route.fulfill({ status: 204 });
      return route.fallback();
    },
  );
}

// Сторінка сервісу в новій вкладці — порожня заглушка: до справжньої адреси нічого не йде.
// Повертає адреси, які вкладки просили.
export async function mockServicePage(context: BrowserContext, url: string): Promise<string[]> {
  const visits: string[] = [];
  await context.route(`${url}**`, (route) => {
    visits.push(route.request().url());
    return route.fulfill({ contentType: "text/html", body: "<title>Сервіс</title>" });
  });
  return visits;
}

type Tabs = { handles: Window[]; focused: number };

// Запам'ятовує вкладки, які відкрила борда; викликати до `goto`. Вкладки справжні.
// `countFocus` — борда дістає обгортку, що рахує `focus()`: у headless Chromium фокус вкладки інакше не побачити.
export async function trackTabs(page: Page, { countFocus = false }: { countFocus?: boolean } = {}): Promise<void> {
  await page.addInitScript((counting) => {
    const tabs: Tabs = { handles: [], focused: 0 };
    Object.assign(window, { tabs });
    const open = window.open.bind(window);
    window.open = (url?: string | URL, target?: string, features?: string) => {
      const handle = open(url, target, features);
      if (handle === null) return null;
      tabs.handles.push(handle);
      if (!counting) return handle;
      // Лише те, чим борда користується.
      return {
        get closed() {
          return handle.closed;
        },
        get location() {
          return handle.location;
        },
        focus: () => {
          tabs.focused += 1;
          handle.focus();
        },
        close: () => {
          handle.close();
        },
      } as unknown as Window;
    };
  }, countFocus);
}

export const openedTabs = (page: Page): Promise<number> => page.evaluate(() => (window as unknown as { tabs: Tabs }).tabs.handles.length);

export const focusedTabs = (page: Page): Promise<number> => page.evaluate(() => (window as unknown as { tabs: Tabs }).tabs.focused);

const closedTabs = (page: Page): Promise<number> =>
  page.evaluate(() => (window as unknown as { tabs: Tabs }).tabs.handles.filter((handle) => handle.closed).length);

// Людина закриває вкладку. Чекаємо, доки сторінка борди це побачить: лише тоді можна сунути годинник.
export async function closeTab(page: Page, tab: Page): Promise<void> {
  const before = await closedTabs(page);
  await tab.close();
  await expect.poll(() => closedTabs(page)).toBe(before + 1);
}

const SETTINGS_PATH = "/board/settings";

// Розділи налаштувань у порядку бічного меню й адреси з контракту (docs/new-ui/api.md).
export const SECTION_ADDRESSES: [string, string][] = [
  ["Мови пошуку", "/settings/languages"],
  ["Якість відтворення", "/settings/quality"],
  ["Ліміти завантажень", "/settings/limits"],
  ["Розклад перевірок", "/settings/schedule"],
  ["Трекери", "/settings/trackers"],
  ["Сервіси", "/settings/services"],
];
export const STATUS_ADDRESS = "/settings/status";
export const addressOf = (section: string): string => SECTION_ADDRESSES.find(([name]) => name === section)?.[1] ?? STATUS_ADDRESS;

// Трекер у `GET /board/trackers`.
export type TrackerItem = { id: number; name: string; privacy: "public" | "semi_private" | "private"; enabled: boolean; problem: string | null };

export const tracker = (id: number, name: string, patch: Partial<TrackerItem> = {}): TrackerItem => ({ id, name, privacy: "private", enabled: true, problem: null, ...patch });

// Перелік трекерів, що збігається з формою налаштувань: назви з `trackers`, вимкнені в slate — з `disabled_trackers`.
function trackersOf(form: { reads?: Answer[] }): TrackerItem[] | null {
  const data = (form.reads?.[0]?.json ?? settingsForm()) as Partial<SettingsData>;
  const { trackers, settings } = data;
  if (!Array.isArray(trackers) || settings === undefined) return null;
  return trackers.map((name, at) => tracker(at + 1, name, { enabled: !settings.disabled_trackers.includes(name) }));
}

export const mockTrackers = (page: Page, reply: TrackerItem[] | null | Reply): Promise<void> =>
  mockGet(page, "/board/trackers", Array.isArray(reply) || reply === null ? { json: { items: reply } } : reply);

// Налаштування з підміненим API. Відкриваються на «Стані системи» (або на `at`). Повертає тіла збережень і лічильники читань і збережень.
// `trackers` — відповідь `GET /board/trackers`; типово це трекери з форми.
export async function openCabinet(
  page: Page,
  { patch = {}, form = {}, at = STATUS_ADDRESS, trackers }: { patch?: Partial<Account>; form?: { reads?: Answer[]; saves?: Answer[] }; at?: string; trackers?: TrackerItem[] | null | Reply } = {},
) {
  const fetches = await recordFetches(page);
  const saved = await mockSettings(page, form);
  await mockAccount(page, patch);
  await mockTrackers(page, trackers === undefined ? trackersOf(form) : trackers);
  await page.goto(at);
  if (at.startsWith("/settings") || at === "/account") await expect(sectionIndex(page).or(statusHeading(page))).toBeVisible();
  return { saved, reads: () => fetches("GET", SETTINGS_PATH), saves: () => fetches("PUT", SETTINGS_PATH) };
}

// «Стан системи» — окремий вигляд без меню розділів: заголовок і перехід до налаштувань.
export const statusHeading = (page: Page): Locator => page.getByRole("heading", { level: 2, name: "Стан системи", exact: true });
export const enterSettings = (page: Page): Locator => page.getByRole("main").getByRole("link", { name: "Налаштування", exact: true });

export const sectionIndex = (page: Page): Locator => page.getByRole("navigation", { name: "Розділи налаштувань" });

// Розділ з бічного меню налаштувань: посилання з адресою.
export const sectionLink = (page: Page, section: string): Locator => sectionIndex(page).getByRole("link", { name: section, exact: true });

// Перехід до розділу з бічного меню; повертає вміст сторінки.
export async function openSettings(page: Page, section = "Мови пошуку"): Promise<Locator> {
  // З «Стану системи» меню розділів нема: спершу «Налаштування». Спершу чекаємо, поки сторінка покаже котрийсь із двох виглядів.
  await expect(sectionIndex(page).or(statusHeading(page))).toBeVisible();
  if (section !== "Стан системи" && !(await sectionIndex(page).isVisible())) await enterSettings(page).click();
  if (section === "Стан системи" && !(await sectionIndex(page).isVisible())) {
    await expect(statusHeading(page)).toBeVisible();
    return page.getByRole("main");
  }
  await sectionLink(page, section).click();
  await expect(page).toHaveURL(addressOf(section));
  await expect(page.getByRole("heading", { level: 2, name: section, exact: true })).toBeVisible();
  return page.getByRole("main");
}

export const saveButton = (page: Page): Locator => page.getByRole("button", { name: "Зберегти й повернутися", exact: true });
