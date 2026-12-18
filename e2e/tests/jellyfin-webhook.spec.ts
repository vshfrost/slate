import { expect, test } from "@playwright/test";

import { bearer, JELLYFIN_WEBHOOK_SECRET, playedRows, uniqueMarker } from "../support/stack";

const PATH = "/jellyfin/webhook";
const secret = bearer(JELLYFIN_WEBHOOK_SECRET);

/** Тіло, яке шле плагін Webhook: шаблон з SL-46 віддає саме ці поля. */
const movie = (title: string, extra: Record<string, unknown> = {}) => ({
  NotificationType: "PlaybackStop",
  ItemType: "Movie",
  Name: title,
  Year: 2021,
  PlayedToCompletion: true,
  UtcTimestamp: "2026-01-01T20:30:00.0000000Z",
  ...extra,
});
const episode = (series: string, season: number, number: number, at: string) => ({
  NotificationType: "PlaybackStop",
  ItemType: "Episode",
  Name: `Серія ${number}`,
  SeriesName: series,
  SeasonNumber: season,
  EpisodeNumber: number,
  PlayedToCompletion: true,
  UtcTimestamp: at,
});

test("без секрету → 401, нічого не пишеться", async ({ request }) => {
  const title = uniqueMarker("film");
  const response = await request.post(PATH, { data: movie(title) });
  expect(response.status()).toBe(401);
  expect(playedRows(title)).toEqual([]);
});

test("хибний секрет → 401, нічого не пишеться", async ({ request }) => {
  const title = uniqueMarker("film");
  const response = await request.post(PATH, { data: movie(title), headers: bearer("not-the-webhook-secret-at-all") });
  expect(response.status()).toBe(401);
  expect(playedRows(title)).toEqual([]);
});

test("не Bearer-схема → 401", async ({ request }) => {
  const title = uniqueMarker("film");
  const response = await request.post(PATH, { data: movie(title), headers: { Authorization: `Basic ${JELLYFIN_WEBHOOK_SECRET}` } });
  expect(response.status()).toBe(401);
  expect(playedRows(title)).toEqual([]);
});

test("секрет перевіряється раніше за тіло: хибне тіло без секрету → 401", async ({ request }) => {
  const response = await request.post(PATH, { data: { nonsense: true } });
  expect(response.status()).toBe(401);
});

test("додивлений фільм з правильним секретом → запис: назва, рік, коли", async ({ request }) => {
  const title = uniqueMarker("film");
  const response = await request.post(PATH, { data: movie(title), headers: secret });
  expect(response.status()).toBeLessThan(300);
  expect(playedRows(title)).toEqual([
    { kind: "movie", title, year: 2021, season: null, last_episode: null, played_at: "2026-01-01T20:30:00+00:00" },
  ]);
});

test("плагін шле числа й булеве рядками (шаблон у лапках) — фільм усе одно записується", async ({ request }) => {
  const title = uniqueMarker("film");
  const response = await request.post(PATH, {
    data: movie(title, { Year: "2021", PlayedToCompletion: "True" }),
    headers: secret,
  });
  expect(response.status()).toBeLessThan(300);
  expect(playedRows(title)).toHaveLength(1);
});

test("та сама подія вдруге → один запис", async ({ request }) => {
  const title = uniqueMarker("film");
  for (let i = 0; i < 2; i++) {
    const response = await request.post(PATH, { data: movie(title), headers: secret });
    expect(response.status()).toBeLessThan(300);
  }
  expect(playedRows(title)).toHaveLength(1);
});

test("наступна серія того ж сезону оновлює запис, серія іншого сезону — новий запис", async ({ request }) => {
  const series = uniqueMarker("show");
  for (const [season, number, at] of [
    [1, 3, "2026-01-01T21:00:00.0000000Z"],
    [1, 4, "2026-01-02T21:15:00.0000000Z"],
    [2, 1, "2026-01-05T22:00:00.0000000Z"],
  ] as const) {
    const response = await request.post(PATH, { data: episode(series, season, number, at), headers: secret });
    expect(response.status()).toBeLessThan(300);
  }
  expect(playedRows(series)).toEqual([
    { kind: "season", title: series, year: null, season: 1, last_episode: 4, played_at: "2026-01-02T21:15:00+00:00" },
    { kind: "season", title: series, year: null, season: 2, last_episode: 1, played_at: "2026-01-05T22:00:00+00:00" },
  ]);
});

test("перегляд не до кінця → 2xx, нічого не пишеться", async ({ request }) => {
  const title = uniqueMarker("film");
  const response = await request.post(PATH, { data: movie(title, { PlayedToCompletion: false }), headers: secret });
  expect(response.status()).toBeLessThan(300);
  expect(playedRows(title)).toEqual([]);
});

test("інші події (ItemAdded) → 2xx, нічого не пишеться", async ({ request }) => {
  const title = uniqueMarker("film");
  const response = await request.post(PATH, { data: movie(title, { NotificationType: "ItemAdded" }), headers: secret });
  expect(response.status()).toBeLessThan(300);
  expect(playedRows(title)).toEqual([]);
});

test("додивлена серія без номера сезону → 422, нічого не пишеться", async ({ request }) => {
  const series = uniqueMarker("show");
  const { SeasonNumber: _season, ...body } = episode(series, 1, 1, "2026-01-01T21:00:00.0000000Z");
  const response = await request.post(PATH, { data: body, headers: secret });
  expect(response.status()).toBe(422);
  expect(playedRows(series)).toEqual([]);
});
