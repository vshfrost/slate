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

test("видача версій віддає факти й серії, але не лінк, hash і дані входу", async ({ request }) => {
  const query = uniqueMarker("версії");
  await prowlarr.releases(query, [release(`${query} 2024 1080p WEB-DL Ukr`, "facts-a")]);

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

  const rows = [...body["groups"].flatMap((g: any) => g.rows), body["best_download"]].filter(Boolean);
  expect(rows.length).toBeGreaterThan(0);
  for (const row of rows) {
    expect(row).toHaveProperty("facts");
    expect(row).toHaveProperty("episodes");
    expect(row.facts.video.codec).toBeTruthy();
  }

  const text = JSON.stringify(body);
  expect(text).not.toContain("magnet:");
  expect(text).not.toContain("apikey");
  expect(text).not.toContain("fake-prowlarr");
  expect(text).not.toContain("info_hash");
  expect(text).not.toContain("torrent_url");
  expect(text).not.toMatch(/"link"/);
  expect(text).not.toMatch(/[0-9a-f]{40}/);
});

test("друга видача тієї самої роздачі бере прочитане з памʼяті й так само не віддає hash", async ({ request }) => {
  const first = uniqueMarker("памʼять-а");
  const second = uniqueMarker("памʼять-б");
  const searched = async (query: string, guid: string) => {
    await prowlarr.releases(query, [release(`${query} 2024 1080p WEB-DL Ukr`, guid)]);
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
    return body;
  };

  await searched(first, "memory-a");
  const body = await searched(second, "memory-a");

  const rows = [...body["groups"].flatMap((g: any) => g.rows), body["best_download"]].filter(Boolean);
  expect(rows.length).toBeGreaterThan(0);
  for (const row of rows) expect(row.facts.video.codec).toBeTruthy();

  const text = JSON.stringify(body);
  expect(text).not.toContain("info_hash");
  expect(text).not.toMatch(/[0-9a-f]{40}/);
});
