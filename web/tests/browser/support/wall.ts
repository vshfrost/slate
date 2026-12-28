import type { Locator, Page } from "@playwright/test";

import type { WallItem, WallPage } from "../../../src/api";
import { mockGet, type Reply, type Responder } from "./test";

// Поля стану стіни (SL-182): API їх віддає, а тип борди ще без них — доповнює код.
type WallState = { unopened: boolean; new_episodes: boolean; problem: { kind: "error" | "missing" | "stalled"; reason: string } | null };
export type StateItem = WallItem & WallState;

export const item = (n: number, patch: Partial<StateItem> = {}): StateItem => ({
  id: `w${String(n)}`,
  title: `Тайтл ${String(n)}`,
  year: 2020,
  poster: `/works/w${String(n)}/poster?size=small`,
  available: false,
  downloading: null,
  watched: false,
  found: false,
  wishlist: false,
  unopened: false,
  new_episodes: false,
  problem: null,
  ...patch,
});

export const items = (count: number): WallItem[] => Array.from({ length: count }, (_, n) => item(n + 1));

// Відповідь як у справжнього API: частина списку за limit і offset з адреси.
export function wallPart(url: URL, all: WallItem[], unavailable: string[] = []): Reply {
  const limit = Number(url.searchParams.get("limit"));
  const offset = Number(url.searchParams.get("offset"));
  const body: WallPage = { items: all.slice(offset, offset + limit), total: all.length, unavailable };
  return { json: body };
}

// Порожній прямокутник 2:3 замість постера тайтла чи запису листа очікування: постери теж віддає API.
export async function mockPosters(page: Page): Promise<void> {
  await page.route(
    (url) => /^\/(?:works|board\/waitlist)\/[^/]+\/poster$/.test(url.pathname),
    (route) => route.fulfill({ contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" width="2" height="3"/>' }),
  );
}

// Підміняє стіну з постерами: списком (читається на кожен запит) чи своїм відповідачем.
// Повертає адреси запитів стіни по порядку.
export async function mockWall(page: Page, reply: WallItem[] | Responder): Promise<URL[]> {
  const requests: URL[] = [];
  await mockPosters(page);
  await mockGet(page, "/board/titles", (url) => {
    requests.push(url);
    return Array.isArray(reply) ? wallPart(url, reply) : reply(url);
  });
  return requests;
}

export const offsets = (requests: URL[]) => requests.map((url) => url.searchParams.get("offset"));

export const wallLinks = (page: Page): Locator => page.getByRole("list", { name: "Тайтли" }).getByRole("link");
