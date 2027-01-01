import { expect, test } from "@playwright/test";

import { catalog, newTmdbId, uniqueMarker } from "../support/stack";

async function series(name: string): Promise<number> {
  const id = newTmdbId();
  await catalog.title({
    query: name, id, title: name, media_type: "tv", runtime: 0,
    names: { "uk-UA": name, "en-US": name }, release_date: "2019-05-01",
    seasons: [
      { season_number: 1, episode_count: 8, premiere_date: "2019-05-01" },
      { season_number: 2, episode_count: 10, premiere_date: "2020-05-01" },
      { season_number: 3, premiere_date: "2099-05-01" },
    ],
  });
  return id;
}

test("GET /board/catalog?group=series: серіал один раз із кількістю сезонів, номер сезону зрізано із запиту", async ({ request }) => {
  const name = uniqueMarker("Archive");
  const id = await series(name);
  const response = await request.get("/board/catalog", { params: { query: `${name} S67`, group: "series" } });
  expect(response.status()).toBe(200);
  const body = (await response.json()) as { title: string; season: number | null; items: Record<string, unknown>[] };
  expect(body.title).toBe(name);
  expect(body.season).toBe(67);
  const found = body.items.filter((item) => item["tmdb_id"] === id);
  expect(found).toHaveLength(1);
  expect(found[0]).toMatchObject({ kind: "tv", title: name, in_collection: false, in_waitlist: false, seasons: 3 });
});

test("GET /board/catalog?group=series без номера сезону: season null, запит не зрізано", async ({ request }) => {
  const name = uniqueMarker("Archive");
  await series(name);
  const body = (await (await request.get("/board/catalog", { params: { query: name, group: "series" } })).json()) as {
    title: string; season: number | null;
  };
  expect(body.title).toBe(name);
  expect(body.season).toBeNull();
});

test("GET /board/catalog/seasons?group=series: сезони за зростанням, з кількістю серій і «ще не вийшов»", async ({ request }) => {
  const id = await series(uniqueMarker("Archive"));
  const response = await request.get("/board/catalog/seasons", { params: { tmdb_id: id, group: "series" } });
  expect(response.status()).toBe(200);
  expect(await response.json()).toEqual({
    status: "ok",
    items: [
      { season: 1, episodes: 8, upcoming: false, in_collection: false, in_waitlist: false },
      { season: 2, episodes: 10, upcoming: false, in_collection: false, in_waitlist: false },
      { season: 3, episodes: null, upcoming: true, in_collection: false, in_waitlist: false },
    ],
  });
});

test("GET /board/catalog/seasons?group=series: серіал без сезонів у каталозі — status none", async ({ request }) => {
  const name = uniqueMarker("Archive");
  const id = newTmdbId();
  await catalog.title({
    query: name, id, title: name, media_type: "tv", runtime: 0,
    names: { "uk-UA": name, "en-US": name }, release_date: "2019-05-01", seasons: [],
  });
  const body = await (await request.get("/board/catalog/seasons", { params: { tmdb_id: id, group: "series" } })).json();
  expect(body).toEqual({ status: "none", items: [] });
});
