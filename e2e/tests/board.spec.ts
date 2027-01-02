import { expect, test } from "@playwright/test";

const ADDRESSES = ["/", "/title/42", "/search", "/search/abc-1", "/add", "/wait", "/account"];

for (const path of ADDRESSES) {
  test(`борда відкривається без входу на ${path}`, async ({ request }) => {
    const response = await request.get(path);
    expect(response.status()).toBe(200);
    expect(response.headers()["content-type"]).toContain("text/html");
    expect(await response.text()).toContain('<div id="root">');
  });
}

test("скрипт і стилі, які вказує сторінка борди, віддаються", async ({ request }) => {
  const page = await (await request.get("/")).text();
  const assets = [...page.matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g)].map((match) => match[1] ?? "");
  expect(assets.some((asset) => asset.endsWith(".js"))).toBe(true);
  expect(assets.some((asset) => asset.endsWith(".css"))).toBe(true);
  for (const asset of assets) {
    expect((await request.get(asset)).status()).toBe(200);
  }
});

test("невідома адреса — 404 у єдиному форматі помилок", async ({ request }) => {
  const response = await request.get("/nothing/here");
  expect(response.status()).toBe(404);
  expect(Object.keys(await response.json()).sort()).toEqual(["code", "correlation_id", "field_errors", "message"]);
});
