import { expect, test as base, type Page, type Request as SentRequest } from "@playwright/test";

import type { NoticeList } from "../../../src/notices/api";

export { expect };

// Дзвіночок опитує цей шлях на кожній сторінці. Типово сповіщень нема; свій `mockGet` цю відповідь перекриває.
export const BELL = "/board/notifications";
const NO_NOTICES: NoticeList = { unread: 0, items: [] };
// Поле пошуку питає каталог на кожне введення. Типово збігів нема; свій `mockGet` цю відповідь перекриває.
const CATALOG = "/board/catalog";
// Панель «Фільтри» питає список жанрів колекції. Типово жанрів нема (поля жанру нема); свій `mockGet` це перекриває.
const GENRES = "/board/genres";
// Розділ «Акаунти» питає список акаунтів. Типово один «Спільний»; свій `mockGet` це перекриває.
export const VIEWERS = "/board/viewers";
export const SHARED_VIEWERS = { items: [{ id: "6f1c9a52-3d0e-4f7b-8a21-5c9e4b7d1a30", name: "Спільний" }] };
// Лист очікування питає кабінет про час наступної перевірки. Типово кабінет не відповідає (відлік без часу); свій `mockGet` це перекриває.
const ACCOUNT = "/board/account";

// Відповідь підміненого API: код (типово 200) і тіло JSON, або "offline" — мережа не відповіла.
export type Reply = { status?: number; json?: unknown } | "offline";
export type Responder = (url: URL) => Reply | Promise<Reply>;

// Сторінку й файли зібраної борди віддає статичний сервер; усе інше — API.
function isBoardFile(request: SentRequest, board: string): boolean {
  const { origin, pathname } = new URL(request.url());
  if (origin !== board) return false;
  return request.resourceType() === "document" || /^\/(assets|fonts)\//.test(pathname) || pathname === "/favicon.ico";
}

// Кожен тест бере `test` звідси: запит, якого він не підмінив, обривається й валить тест.
export const test = base.extend<{ unmocked: string[] }>({
  unmocked: [
    async ({ context, baseURL }, provide) => {
      const board = new URL(String(baseURL)).origin;
      const unmocked: string[] = [];
      await context.route("**/*", (route) => {
        const request = route.request();
        if (isBoardFile(request, board)) return route.continue();
        unmocked.push(`${request.method()} ${request.url()}`);
        return route.abort();
      });
      // Зареєстрований пізніше за сторожа, тож спрацьовує раніше. Інший метод чи хост лишається непідміненим.
      await context.route(
        (url) => url.origin === board && url.pathname === BELL,
        (route) => (route.request().method() === "GET" ? route.fulfill({ json: NO_NOTICES }) : route.fallback()),
      );
      await context.route(
        (url) => url.origin === board && url.pathname === CATALOG,
        (route) => (route.request().method() === "GET" ? route.fulfill({ json: { items: [] } }) : route.fallback()),
      );
      await context.route(
        (url) => url.origin === board && url.pathname === GENRES,
        (route) => (route.request().method() === "GET" ? route.fulfill({ json: { items: [] } }) : route.fallback()),
      );
      await context.route(
        (url) => url.origin === board && url.pathname === VIEWERS,
        (route) => (route.request().method() === "GET" ? route.fulfill({ json: SHARED_VIEWERS }) : route.fallback()),
      );
      await context.route(
        (url) => url.origin === board && url.pathname === ACCOUNT,
        (route) => (route.request().method() === "GET" ? route.fulfill({ status: 503, json: { code: "unavailable", message: "Кабінет не відповідає" } }) : route.fallback()),
      );
      await provide(unmocked);
      expect(unmocked, "запити до непідміненого API").toEqual([]);
    },
    { auto: true },
  ],
});

// Підміняє GET за шляхом (з будь-яким рядком запиту). Інший метод лишається непідміненим.
export async function mockGet(page: Page, path: string, reply: Reply | Responder): Promise<void> {
  await page.route(
    (url) => url.pathname === path,
    async (route) => {
      if (route.request().method() !== "GET") return route.fallback();
      const answer = typeof reply === "function" ? await reply(new URL(route.request().url())) : reply;
      if (answer === "offline") return route.abort();
      return route.fulfill({ status: answer.status ?? 200, json: answer.json });
    },
  );
}

// Запит зі зміною (POST, PUT, DELETE): mockGet підміняє лише GET. Інший метод лишається непідміненим.
// Повертає запити по порядку.
export async function mockSend(
  page: Page,
  method: "POST" | "PUT" | "DELETE",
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
