import { expect, test } from "@playwright/test";

import { FAKE_TORRSERVER_URL, uniqueMarker } from "../support/stack";

const BAD_VALUES: [string, string][] = [
  ["kind", "book"],
  ["period", "1990s"],
  ["availability", "everything"],
  ["quick", "favourite"],
  ["sort", "random"],
];

for (const [name, value] of BAD_VALUES) {
  test(`невідоме значення ${name}=${value} → 422 у єдиному форматі помилок`, async ({ request }) => {
    const response = await request.get("/board/titles", { params: { [name]: value } });
    expect(response.status()).toBe(422);
    expect(Object.keys(await response.json()).sort()).toEqual(["code", "correlation_id", "field_errors", "message"]);
  });
}

test("значення з контракту приймаються, а кожен тайтл має поле kind", async ({ request }) => {
  const values: [string, string][] = [
    ["kind", "movie"],
    ["kind", "tv"],
    ["period", "from2020"],
    ["period", "2010s"],
    ["period", "2000s"],
    ["period", "before2000"],
    ["availability", "ready"],
    ["availability", "downloading"],
    ["availability", "problem"],
    ["availability", "unavailable"],
    ["quick", "unwatched"],
    ["quick", "new_episodes"],
    ["sort", "relevance"],
    ["sort", "added"],
    ["sort", "title"],
    ["sort", "year"],
    ["sort", "last_played"],
  ];
  for (const [name, value] of values) {
    const response = await request.get("/board/titles", { params: { [name]: value } });
    expect(response.status(), `${name}=${value}`).toBe(200);
  }
  // Торент у TorrServer без журналу slate потрапляє на стіну без твору: kind у нього null, але поле є.
  const title = uniqueMarker("Film");
  const hash = [...title].map((c) => c.charCodeAt(0).toString(16)).join("").padEnd(40, "0").slice(0, 40);
  await fetch(`${FAKE_TORRSERVER_URL}/torrents`, { method: "POST", body: JSON.stringify({ action: "add", hash, title }) });
  const wall = (await (await request.get("/board/titles?limit=200")).json()) as { items: { title: string }[] };
  expect(wall.items.some((item) => item.title.includes(title))).toBe(true);
  for (const item of wall.items) {
    expect(item).toHaveProperty("kind");
  }
});
