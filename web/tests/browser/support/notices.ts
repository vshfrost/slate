import type { Locator, Page } from "@playwright/test";

import type { Answer, Notice } from "../../../src/notices/api";
import { BELL } from "./test";
import { mockPosters } from "./wall";

export const notice = (patch: Partial<Notice> = {}): Notice => ({
  id: "n1",
  kind: "downloaded",
  title: "⬇️ готово в Jellyfin",
  text: "Dune",
  at: "2026-01-02T10:00:00Z",
  unread: true,
  link: { kind: "title", id: "t1" },
  ...patch,
});

export const bell = (page: Page, name = "Сповіщення"): Locator =>
  page.getByRole("navigation", { name: "Меню" }).getByRole("button", { name, exact: true });

export const noticesWindow = (page: Page): Locator => page.getByRole("dialog", { name: "Сповіщення", exact: true });

type Server = {
  items: Notice[]; // тест міняє, як міняв би сервер
  writes: { method: string; path: string }[]; // «прочитано» й «прибрати», по порядку
  reads: number; // скільки разів віддано список
  answer: Answer; // що відповідає сервер на дію сповіщення
};

// Сервер сповіщень у пам'яті: читання, «прочитано» й «прибрати» міняють його стан, як справжній. Викликати до `goto`.
export async function mockNotices(page: Page, initial: Notice[]): Promise<Server> {
  await mockPosters(page);
  const server: Server = { items: initial, writes: [], reads: 0, answer: { status: "done", text: "Ще чекаємо (на борді)" } };
  await page.route(
    (url) => url.pathname === BELL || url.pathname.startsWith(`${BELL}/`),
    (route) => {
      const method = route.request().method();
      const path = new URL(route.request().url()).pathname;
      if (method === "GET" && path === BELL) {
        server.reads += 1;
        return route.fulfill({ json: { unread: server.items.filter((item) => item.unread).length, items: server.items } });
      }
      if (method === "POST" && path === `${BELL}/read`) {
        server.writes.push({ method, path });
        server.items = server.items.map((item) => ({ ...item, unread: false }));
        return route.fulfill({ status: 204 });
      }
      if (method === "POST" && path.includes("/actions/")) {
        server.writes.push({ method, path });
        const id = path.split("/")[3];
        server.items = server.items.map((item) => (item.id === id ? { ...item, actions: [], resolved: server.answer.text } : item));
        return route.fulfill({ json: server.answer });
      }
      if (method === "DELETE" && path.startsWith(`${BELL}/`)) {
        server.writes.push({ method, path });
        server.items = server.items.filter((item) => path !== `${BELL}/${item.id}`);
        return route.fulfill({ status: 204 });
      }
      return route.fallback();
    },
  );
  return server;
}
