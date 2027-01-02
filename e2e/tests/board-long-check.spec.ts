import { expect, test } from "@playwright/test";

import { prowlarr, uniqueMarker } from "../support/stack";

const release = (title: string, guid: string) => ({
  title,
  indexer: "Toloka",
  size: 20 * 1024 ** 3,
  seeders: 120,
  leechers: 3,
  categories: [{ id: 2000 }],
  downloadUrl: `http://fake-prowlarr:9696/1/download?apikey=e2e-fake-prowlarr-key&link=${guid}`,
});

const rowsOf = (body: Record<string, any>) =>
  [...body["groups"].flatMap((g: any) => g.rows), body["best_download"]].filter(Boolean);

test("видача версій віддає джерело й час заміру швидкості та стан довшої перевірки", async ({ request }) => {
  const query = uniqueMarker("замір");
  await prowlarr.releases(query, [release(`${query} 2024 1080p WEB-DL Ukr`, "speed-a")]);

  const started = await request.post("/board/searches", { data: { query } });
  expect(started.status()).toBe(202);
  const { id } = await started.json();

  let body: Record<string, any> = {};
  await expect
    .poll(async () => {
      body = await (await request.get(`/board/searches/${id}`)).json();
      return body["status"];
    })
    .toBe("ready");

  const rows = rowsOf(body);
  expect(rows.length).toBeGreaterThan(0);
  for (const row of rows) {
    expect(row).toHaveProperty("have_mbps");
    expect(["measured", "estimated", null]).toContain(row.speed_source);
    expect(row).toHaveProperty("measured_at");
    expect(row.speed_source === "measured").toBe(row.measured_at !== null);
    expect(row.long_check).toBe("idle");
  }
});

test("«Перевірити довше»: 202 «checking», повтор не ставить другу перевірку, рядок завершується станом", async ({ request }) => {
  const query = uniqueMarker("довше");
  await prowlarr.releases(query, [release(`${query} 2024 1080p WEB-DL Ukr`, "long-a")]);

  const started = await request.post("/board/searches", { data: { query } });
  const { id } = await started.json();
  let body: Record<string, any> = {};
  await expect
    .poll(async () => {
      body = await (await request.get(`/board/searches/${id}`)).json();
      return body["status"];
    })
    .toBe("ready");
  const { n } = rowsOf(body)[0];

  const first = await request.post(`/board/searches/${id}/rows/${n}/check`);
  expect(first.status()).toBe(202);
  expect(await first.json()).toEqual({ status: "checking" });
  const again = await request.post(`/board/searches/${id}/rows/${n}/check`);
  expect(again.status()).toBe(202);
  expect(await again.json()).toEqual({ status: "checking" });

  await expect
    .poll(async () => {
      const view = await (await request.get(`/board/searches/${id}`)).json();
      return rowsOf(view).find((row: any) => row.n === n)?.long_check;
    })
    .toMatch(/^(done|failed)$/);
});

test("«Перевірити довше» для рядка, якого нема, — 404", async ({ request }) => {
  const query = uniqueMarker("нема-рядка");
  await prowlarr.releases(query, [release(`${query} 2024 1080p WEB-DL Ukr`, "long-b")]);
  const started = await request.post("/board/searches", { data: { query } });
  const { id } = await started.json();

  const missing = await request.post(`/board/searches/${id}/rows/99/check`);
  expect(missing.status()).toBe(404);
});
