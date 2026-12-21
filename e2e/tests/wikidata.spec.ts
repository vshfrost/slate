import { expect, test } from "@playwright/test";

import { PROWLARR_API_KEY, prowlarr, telegram, catalog, uniqueMarker, USER_ID, wikidata } from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

const remux = (guid: string) => ({
  title: "Дюна 2021 2160p BDRemux HDR Ukr",
  indexer: "Toloka",
  size: 40 * 1024 ** 3,
  seeders: 100,
  leechers: 3,
  categories: [{ id: 2000 }],
  // .torrent віддає фейковий Prowlarr: без нього роздачу не перевірити.
  downloadUrl: `http://fake-prowlarr:9696/1/download?apikey=${PROWLARR_API_KEY}&link=${guid}`,
});

const resultCaption = async () => {
  const photo = (await telegram.calls()).find((c) => c.method === "sendPhoto");
  return photo ? String(photo.body["caption"]) : "";
};

test("тривалість фільму з Wikidata за IMDb-id: порада рахує бітрейт, запит несе User-Agent slate", async () => {
  const query = uniqueMarker("дюна");
  const id = 1_160_419 + Math.floor(Math.random() * 1000) * 10_000_000;
  await catalog.title({ query, id, title: query, poster_path: "/dune.jpg", runtime: 155 });
  await prowlarr.releases(query, [remux("w1")]);

  await telegram.say(USER_ID, query);

  await expect.poll(resultCaption, { timeout: 20_000 }).toContain("🟢 стрім");
  expect(await resultCaption()).not.toContain("мало даних");
  const asked = (await wikidata.requests()).filter((r) => r.imdb === `tt${id}`);
  expect(asked).toHaveLength(1);
  expect(asked[0]!.userAgent).toMatch(/^slate\//);
});

test("Wikidata мовчить: результат приходить, порада — з перевіреного файлу", async () => {
  const query = uniqueMarker("дюна");
  const id = 1_160_419 + Math.floor(Math.random() * 1000) * 10_000_000;
  await catalog.title({ query, id, title: query, poster_path: "/dune.jpg" });
  await wikidata.silent(id);
  await prowlarr.releases(query, [remux("w2")]);

  await telegram.say(USER_ID, query);

  await expect.poll(resultCaption, { timeout: 20_000 }).toContain("🟢 стрім");
});
