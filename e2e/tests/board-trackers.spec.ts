import { expect, test } from "@playwright/test";

import { API_URL, FAKE_PROWLARR_URL } from "../support/stack";

type Tracker = { id: number; name: string; privacy: string; enabled: boolean; problem: string | null };

const PASSWORD = "E2E-open-password-7391";
const indexer = (id: number, name: string, privacy: string, enable = true) => ({
  id,
  name,
  privacy,
  enable,
  fields: [{ name: "password", value: PASSWORD }],
});
const control = (path: string, body: unknown) =>
  fetch(`${FAKE_PROWLARR_URL}${path}`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
const listed = async (request: import("@playwright/test").APIRequestContext) => {
  const response = await request.get(`${API_URL}/board/trackers`);
  expect(response.status()).toBe(200);
  return ((await response.json()) as { items: Tracker[] | null }).items;
};

test.afterEach(async () => {
  await control("/__down", { down: false });
  await control("/__indexers", { indexers: [], statuses: [] });
});

test("GET /board/trackers: id, назва, приватність, увімкнено, проблема; без ключів і паролів", async ({ request }) => {
  const soon = new Date(Date.now() + 3_600_000).toISOString();
  await control("/__indexers", {
    indexers: [indexer(7, "Toloka", "private"), indexer(3, "Rutracker", "semiPrivate"), indexer(9, "Knaben", "public", false)],
    statuses: [{ indexerId: 3, disabledTill: soon }],
  });
  const response = await request.get(`${API_URL}/board/trackers`);
  expect(response.status()).toBe(200);
  expect(await response.text()).not.toContain(PASSWORD);
  const items = ((await response.json()) as { items: Tracker[] }).items;
  const byId = Object.fromEntries(items.map((item) => [item.id, item]));
  expect(items).toHaveLength(3);
  expect(byId[7]).toEqual({ id: 7, name: "Toloka", privacy: "private", enabled: true, problem: null });
  expect(byId[3]).toMatchObject({ name: "Rutracker", privacy: "semi_private", enabled: true });
  expect(byId[3]?.problem).toEqual(expect.stringMatching(/\S/));
  expect(byId[9]).toMatchObject({ name: "Knaben", privacy: "public", enabled: true });
  expect(byId[9]?.problem).toEqual(expect.stringMatching(/\S/));
});

test("GET /board/trackers: трекер, вимкнений у Slate, має enabled=false", async ({ request }) => {
  await control("/__indexers", { indexers: [indexer(7, "Toloka", "private"), indexer(3, "Rutracker", "private")], statuses: [] });
  const current = (await (await request.get(`${API_URL}/board/settings`)).json()) as { revision: string; settings: Record<string, unknown> };
  const put = (off: string[]) =>
    request.put(`${API_URL}/board/settings`, { data: { revision: current.revision, ...current.settings, disabled_trackers: off } });
  try {
    expect((await put(["Rutracker"])).status()).toBe(200);
    const items = (await listed(request)) ?? [];
    expect(items.find((item) => item.id === 3)?.enabled).toBe(false);
    expect(items.find((item) => item.id === 7)?.enabled).toBe(true);
  } finally {
    const after = (await (await request.get(`${API_URL}/board/settings`)).json()) as { revision: string };
    await request.put(`${API_URL}/board/settings`, { data: { revision: after.revision, ...current.settings, disabled_trackers: current.settings["disabled_trackers"] } });
  }
});

test("GET /board/trackers: Prowlarr мовчить → items: null", async ({ request }) => {
  await control("/__indexers", { indexers: [indexer(7, "Toloka", "private")], statuses: [] });
  await control("/__down", { down: true });
  expect(await listed(request)).toBeNull();
});

test("POST /board/trackers/<id>/test: ok, а тіло без змін іде в Prowlarr і не повертається людині", async ({ request }) => {
  await control("/__indexers", { indexers: [indexer(7, "Toloka", "private")], statuses: [] });
  const response = await request.post(`${API_URL}/board/trackers/7/test`);
  expect(response.status()).toBe(200);
  const text = await response.text();
  expect(JSON.parse(text)).toMatchObject({ status: "ok" });
  expect(text).not.toContain(PASSWORD);
  const { tested } = (await (await fetch(`${FAKE_PROWLARR_URL}/__tested`)).json()) as { tested: unknown[] };
  expect(tested).toEqual([indexer(7, "Toloka", "private")]);
});
