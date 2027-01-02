import { expect, test } from "@playwright/test";

import { catalog, newTmdbId, runInApp, uniqueMarker } from "../support/stack";

// Лист спільний, а waitlist.spec чекає порожнього: запис цього тайтла прибираємо й після падіння.
let added = 0;

test.afterEach(() => {
  const result = runInApp(`
import asyncio
from bootstrap.container import build_container
from bootstrap.settings import Settings
from infrastructure.db.unit_of_work import unit_of_work_factory

async def main():
    container = build_container(Settings())
    uow = unit_of_work_factory(container.engine)
    async with uow() as tx:
        for entry in await tx.waitlist.all():
            if entry.tmdb_id == ${added}:
                await tx.waitlist.remove(entry.id)
        await tx.commit()
    await container.engine.dispose()

asyncio.run(main())
`);
  expect(result.ok, result.output).toBe(true);
});

test("POST /board/waitlist із сезоном і умовами: запис цього сезону, у відповіді id і version; повтор — already без зміни умов", async ({ request }) => {
  const name = uniqueMarker("Archive");
  const id = newTmdbId();
  added = id;
  await catalog.title({
    query: name, id, title: name, media_type: "tv", runtime: 0,
    names: { "uk-UA": name, "en-US": name }, release_date: "2019-05-01",
    seasons: [
      { season_number: 1, episode_count: 8, premiere_date: "2019-05-01" },
      { season_number: 2, episode_count: 10, premiere_date: "2020-05-01" },
    ],
  });
  const conditions = { resolutions: ["4K"], ranges: ["HDR"], sources: ["remux"], languages: ["uk"], auto_add: false };

  const first = await request.post("/board/waitlist", { data: { query: name, tmdb_id: id, kind: "tv", season: 2, conditions } });
  expect(first.status()).toBe(200);
  const body = (await first.json()) as { status: string; id: string; version: number };
  expect(body.status).toBe("added");
  expect(body.id).toMatch(/^[0-9a-f]{32}$/);
  expect(typeof body.version).toBe("number");

  const listed = (await (await request.get("/board/waitlist")).json()) as {
    items: { id: string; season: number | null; conditions: Record<string, unknown> }[];
  };
  const entry = listed.items.find((item) => item.id === body.id);
  expect(entry?.season).toBe(2);
  expect(entry?.conditions).toMatchObject(conditions);

  const again = await request.post("/board/waitlist", {
    data: { query: name, tmdb_id: id, kind: "tv", season: 2, conditions: { ...conditions, auto_add: true, resolutions: ["720p"] } },
  });
  expect(again.status()).toBe(200);
  expect(await again.json()).toMatchObject({ status: "already", id: body.id, version: body.version });
});

test("POST /board/waitlist: сезон 0 і хибна мова — 422 з назвою поля", async ({ request }) => {
  const name = uniqueMarker("Archive");
  const id = newTmdbId();
  added = id;
  await catalog.title({
    query: name, id, title: name, media_type: "tv", runtime: 0,
    names: { "uk-UA": name, "en-US": name }, release_date: "2019-05-01",
    seasons: [{ season_number: 1, episode_count: 8, premiere_date: "2019-05-01" }],
  });
  const conditions = { resolutions: ["4K"], ranges: ["HDR"], sources: ["remux"], languages: ["uk"], auto_add: true };

  const zero = await request.post("/board/waitlist", { data: { query: name, tmdb_id: id, kind: "tv", season: 0 } });
  expect(zero.status()).toBe(422);
  expect(((await zero.json()) as { field_errors: { field: string }[] }).field_errors[0]?.field).toBe("season");

  const foreign = await request.post("/board/waitlist", {
    data: { query: name, tmdb_id: id, kind: "tv", season: 1, conditions: { ...conditions, languages: ["xx"] } },
  });
  expect(foreign.status()).toBe(422);
  expect(((await foreign.json()) as { field_errors: { field: string }[] }).field_errors[0]?.field).toBe("languages");
});
