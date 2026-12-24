import type { Page, Request as SentRequest } from "@playwright/test";

import type { Row, SearchView } from "../../../src/search/types";
import { expect, type Reply } from "./test";
import { mockWall } from "./wall";

export const GB = 1024 ** 3;

export const row = (n: number, quality: string, source: string, patch: Partial<Row> = {}): Row => ({
  n,
  mark: null,
  quality,
  source,
  badge: null,
  best_download: false,
  action: "stream",
  reason: "стрім",
  warning: null,
  have_mbps: 150,
  need_mbps: 17.9,
  size: 20 * GB,
  added: null,
  title: null,
  checked: true,
  ua: true,
  ...patch,
});

export const searchView = (patch: Partial<SearchView> = {}): SearchView => ({
  id: "abc",
  query: "Дюна",
  title: "Дюна: Частина друга",
  year: 2024,
  status: "ready",
  checked: 5,
  total: 5,
  message: null,
  notes: [],
  on_tv: null,
  groups: [],
  best_download: null,
  ...patch,
});

// Запит зі зміною (POST, PUT): mockGet підміняє лише GET. Інший метод лишається непідміненим.
// Повертає запити по порядку.
export async function mockSend(
  page: Page,
  method: "POST" | "PUT",
  path: string,
  reply: Reply | (() => Reply | Promise<Reply>),
): Promise<SentRequest[]> {
  const requests: SentRequest[] = [];
  await page.route(
    (url) => url.pathname === path,
    async (route) => {
      const request = route.request();
      if (request.method() !== method) return route.fallback();
      requests.push(request);
      const answer = typeof reply === "function" ? await reply() : reply;
      if (answer === "offline") return route.abort();
      return route.fulfill({ status: answer.status ?? 200, json: answer.json });
    },
  );
  return requests;
}

export const bodies = (requests: SentRequest[]): unknown[] => requests.map((request): unknown => request.postDataJSON());

export type Fetched = {
  method: string;
  path: string;
  search: string;
  file: { name: string; size: number } | null;
  done: boolean; // відповідь прийшла чи запит зірвався
};

// Журнал fetch у самій сторінці, самих запитів не міняє. Запис з'являється тієї ж миті, що й запит, тож «запиту не
// було» перевіряється без пауз; тут же видно файл у тілі. Викликати до page.goto.
export async function spyFetch(page: Page): Promise<() => Promise<Fetched[]>> {
  await page.addInitScript(() => {
    const log: Fetched[] = [];
    const real = window.fetch.bind(window);
    window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(input instanceof Request ? input.url : input, window.location.href);
      const body = init?.body;
      const entry: Fetched = {
        method: init?.method ?? "GET",
        path: url.pathname,
        search: url.search,
        file: body instanceof File ? { name: body.name, size: body.size } : null,
        done: false,
      };
      log.push(entry);
      try {
        return await real(input, init);
      } finally {
        entry.done = true;
      }
    };
    Object.assign(window, { fetchLog: log });
  });
  return () => page.evaluate(() => (window as unknown as { fetchLog: Fetched[] }).fetchLog);
}

// Порожня стіна. Напис з'являється після відповіді API, тож обробники сторінки вже стоять.
export async function openBoard(page: Page): Promise<void> {
  await mockWall(page, []);
  await page.goto("/");
  await expect(page.getByRole("status")).toHaveText("Тут поки нічого немає");
}

// Час стоїть, доки тест сам його не посуне.
export async function stopClock(page: Page): Promise<void> {
  await page.clock.install({ time: new Date("2026-01-01T00:00:00Z") });
  await page.clock.pauseAt(new Date("2026-01-01T01:00:00Z"));
}

// Чекає кадр: React уже виконав ефекти (зокрема поставив таймер опитування). Через IntersectionObserver,
// а не requestAnimationFrame: той зупиняє годинник тесту.
export const rendered = (page: Page) =>
  page.evaluate(
    () =>
      new Promise<void>((resolve) => {
        const observer = new IntersectionObserver(() => {
          observer.disconnect();
          resolve();
        });
        observer.observe(document.body);
      }),
  );
