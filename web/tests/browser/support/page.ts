import type { Page } from "@playwright/test";

import { BELL } from "./test";

// Помічники в самій сторінці: годинник тесту, кадр і журнал fetch.
// Опитування дзвіночка (`GET /board/notifications`) борда шле сама на кожній сторінці, тож у журнали воно не входить;
// його «прочитано» й «прибрати» — входять.

// Час стоїть, доки тест сам його не посуне. Викликати до відкриття сторінки.
export async function stopClock(page: Page): Promise<void> {
  await page.clock.install({ time: new Date("2026-01-01T00:00:00Z") });
  await page.clock.pauseAt(new Date("2026-01-01T01:00:00Z"));
}

// Чекає кадр: React уже виконав ефекти (зокрема поставив таймер опитування), спостерігачі за прокруткою спрацювали.
// Через IntersectionObserver, а не requestAnimationFrame: той зупиняє годинник тесту.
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

export type Fetched = {
  method: string;
  path: string;
  search: string;
  body: unknown; // тіло-рядок як JSON, інакше null
  file: { name: string; size: number } | null;
  done: boolean; // відповідь прийшла чи запит зірвався
};

// Журнал fetch у самій сторінці, самих запитів не міняє. Запис з'являється тієї ж миті, що й запит, тож «запиту не
// було» перевіряється без пауз; тут же видно файл у тілі. Викликати до page.goto.
export async function spyFetch(page: Page): Promise<() => Promise<Fetched[]>> {
  await page.addInitScript((bell) => {
    const log: Fetched[] = [];
    const real = window.fetch.bind(window);
    window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(input instanceof Request ? input.url : input, window.location.href);
      const body = init?.body;
      const method = init?.method ?? "GET";
      if (method === "GET" && url.pathname === bell) return real(input, init);
      const entry: Fetched = {
        method,
        path: url.pathname,
        search: url.search,
        body: typeof body === "string" ? (JSON.parse(body) as unknown) : null,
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
  }, BELL);
  return () => page.evaluate(() => (window as unknown as { fetchLog: Fetched[] }).fetchLog);
}

export type Sent = { method: string; path: string; body: unknown };

// Із того самого журналу — лише запити зі зміною (усе, крім GET). Викликати до відкриття сторінки.
export async function spyWrites(page: Page): Promise<() => Promise<Sent[]>> {
  const calls = await spyFetch(page);
  return async () =>
    (await calls()).filter((call) => call.method !== "GET").map(({ method, path, body }) => ({ method, path, body }));
}

// Із того самого журналу — скільки було запитів за методом і шляхом. Викликати до `goto`.
export async function recordFetches(page: Page): Promise<(method: string, path: string) => Promise<number>> {
  const calls = await spyFetch(page);
  return async (method, path) => (await calls()).filter((call) => call.method === method && call.path === path).length;
}

// Шляхи, які сторінка просила через fetch, по порядку, як їх бачить браузер. Викликати до `goto`.
export function fetchedPaths(page: Page): string[] {
  const asked: string[] = [];
  page.on("request", (request) => {
    const { pathname } = new URL(request.url());
    if (request.resourceType() !== "fetch" || (request.method() === "GET" && pathname === BELL)) return;
    asked.push(pathname);
  });
  return asked;
}
