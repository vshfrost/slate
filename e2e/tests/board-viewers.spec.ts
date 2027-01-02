import { expect, test } from "@playwright/test";

test("GET /board/viewers віддає один акаунт «Спільний» з id і назвою", async ({ request }) => {
  const response = await request.get("/board/viewers");
  expect(response.status()).toBe(200);
  const body = (await response.json()) as { items: { id: string; name: string }[] };
  expect(Object.keys(body)).toEqual(["items"]);
  expect(body.items).toHaveLength(1);
  expect(Object.keys(body.items[0] ?? {}).sort()).toEqual(["id", "name"]);
  expect(body.items[0]?.name).toBe("Спільний");
  expect(body.items[0]?.id).toMatch(/^[0-9a-f-]{36}$/);
});

test("повторний виклик віддає той самий акаунт, а не створює другий", async ({ request }) => {
  const first = (await (await request.get("/board/viewers")).json()) as { items: { id: string }[] };
  const second = (await (await request.get("/board/viewers")).json()) as { items: { id: string }[] };
  expect(second.items).toEqual(first.items);
  expect(second.items).toHaveLength(1);
});
