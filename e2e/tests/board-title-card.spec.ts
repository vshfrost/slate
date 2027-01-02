import { expect, test } from "@playwright/test";

import { FAKE_TORRSERVER_URL, uniqueMarker } from "../support/stack";

type Wall = { items: { id: string; title: string }[] };
type Card = Record<string, unknown>;

/** Торент у TorrServer без журналу slate й без твору: тайтл на стіні. */
async function titleWithoutWork(request: import("@playwright/test").APIRequestContext) {
  const title = uniqueMarker("Card");
  const hash = [...uniqueMarker("h")].map((c) => c.charCodeAt(0).toString(16)).join("").padEnd(40, "0").slice(0, 40);
  await fetch(`${FAKE_TORRSERVER_URL}/torrents`, { method: "POST", body: JSON.stringify({ action: "add", hash, title }) });
  const wall = (await (await request.get("/board/titles?limit=200")).json()) as Wall;
  const found = wall.items.find((item) => item.title.includes(title));
  expect(found, `тайтл «${title}» на стіні`).toBeDefined();
  return found?.id ?? "";
}

test("картка тайтла без твору: нові поля за контрактом, решта полів на місці", async ({ request }) => {
  const id = await titleWithoutWork(request);
  const response = await request.get(`/board/titles/${id}`);
  expect(response.status()).toBe(200);
  const card = (await response.json()) as Card;
  expect(card.tmdb_id).toBeNull();
  expect(card.tmdb_exact).toBe(false);
  expect(card.waits).toEqual([]);
  expect(card.active_seasons).toEqual([]);
  for (const name of ["id", "title", "info_url", "releases", "history", "kind", "overview", "genres", "note"]) {
    expect(card, `поле «${name}»`).toHaveProperty(name);
  }
});
