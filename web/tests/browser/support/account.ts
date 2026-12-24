import type { BrowserContext, Locator, Page } from "@playwright/test";

import type { SaveBody } from "../../../src/account/settingsApi";
import type { Account, Settings, SettingsData } from "../../../src/account/types";
import { expect, mockGet } from "./test";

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

// Записує кожен fetch борди в самій сторінці в мить виклику: відсутність запиту так перевіряється без гонки з мережею.
// Викликати до `goto`. Повертає лічильник запитів за методом і шляхом.
export async function recordFetches(page: Page): Promise<(method: string, path: string) => Promise<number>> {
  await page.addInitScript(() => {
    const log: string[] = [];
    const send = window.fetch.bind(window);
    Object.assign(window, { fetchLog: log });
    window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
      const url = input instanceof Request ? input.url : String(input);
      log.push(`${init?.method ?? "GET"} ${new URL(url, window.location.href).pathname}`);
      return send(input, init);
    };
  });
  return (method, path) =>
    page.evaluate(
      (line) => (window as unknown as { fetchLog: string[] }).fetchLog.filter((one) => one === line).length,
      `${method} ${path}`,
    );
}

// Час стоїть, доки тест сам його не посуне.
export async function stopClock(page: Page): Promise<void> {
  await page.clock.install({ time: new Date("2026-01-01T00:00:00Z") });
  await page.clock.pauseAt(new Date("2026-01-01T01:00:00Z"));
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
