import { expect, test } from "@playwright/test";

import { PROWLARR_API_KEY, prowlarr, telegram, catalog, newTmdbId, uniqueMarker, USER_ID, wikidata } from "../support/stack";
import { searchFor } from "../support/chat";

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
  const card = (await telegram.calls()).find((c) => c.method === "sendRichMessage" && !String(c.body["text"]).includes("Що саме шукаємо?"));
  return card ? String(card.body["text"]) : "";
};

test("тривалість фільму з Wikidata за IMDb-id: порада рахує бітрейт, запит несе User-Agent slate", async () => {
  const query = uniqueMarker("дюна");
  const id = newTmdbId();
  await catalog.title({ query, id, title: query, poster_path: "/dune.jpg", runtime: 155 });
  await prowlarr.releases(query, [remux("w1")]);

  await searchFor(USER_ID, query);

  await expect.poll(resultCaption, { timeout: 20_000 }).toContain("▶️ стрім");
  expect(await resultCaption()).not.toContain("мало даних");
  const asked = (await wikidata.requests()).filter((r) => r.imdb === `tt${id}`);
  expect(asked).toHaveLength(1);
  expect(asked[0]!.userAgent).toMatch(/^slate\//);
});

test("Wikidata мовчить: результат приходить, порада — з перевіреного файлу", async () => {
  const query = uniqueMarker("дюна");
  const id = newTmdbId();
  await catalog.title({ query, id, title: query, poster_path: "/dune.jpg" });
  await wikidata.silent(id);
  await prowlarr.releases(query, [remux("w2")]);

  await searchFor(USER_ID, query);

  await expect.poll(resultCaption, { timeout: 20_000 }).toContain("▶️ стрім");
});
