import { expect, test } from "@playwright/test";

import {
  jellyfin, PROWLARR_API_KEY, prowlarr, serviceLog, telegram, JELLYFIN_API_KEY, catalog, uniqueMarker, USER_ID,
} from "../support/stack";
import { pickFirst, searchFor, titleList } from "../support/chat";

test.beforeEach(async () => {
  await telegram.reset();
});

const release = (title: string, guid: string, extra: Record<string, unknown> = {}) => ({
  title,
  indexer: "Toloka",
  size: 20 * 1024 ** 3,
  seeders: 120,
  leechers: 3,
  categories: [{ id: 2000 }],
  // .torrent віддає фейковий Prowlarr: без нього роздачу не перевірити.
  downloadUrl: `http://fake-prowlarr:9696/1/download?apikey=${PROWLARR_API_KEY}&link=${guid}`,
  ...extra,
});

/** Тексти й підписи нових повідомлень. */
const sent = () => telegram.texts();
/** Правки підтвердження саме цього пошуку: стек спільний, тож інші повідомлення правляться й далі. */
async function acknowledgementEdits(query: string) {
  const calls = await telegram.calls();
  const ack = calls.find((c) => c.method === "sendMessage" && String(c.body["text"]).includes(`Зрозумів, шукаю ${query}`));
  expect(ack?.message_id).toBeTruthy();
  return calls.filter((c) => c.method.startsWith("editMessage") && c.message_id === ack!.message_id);
}

const allSent = async () => JSON.stringify(await telegram.calls());
const logs = () => serviceLog("app") + serviceLog("telegram") + serviceLog("worker");

function expectNoSecrets(text: string): void {
  expect(text).not.toContain(PROWLARR_API_KEY);
  expect(text).not.toContain(JELLYFIN_API_KEY);
  expect(text).not.toContain("fake-prowlarr");
  expect(text).not.toContain("api_key=");
}

test("назва в чаті → підтвердження → результат новим повідомленням з постером, шукали двома мовами", async () => {
  const query = uniqueMarker("дюна");
  const other = uniqueMarker("dune");
  await catalog.title({ query, id: 693134, title: other, poster_path: "/dune.jpg", runtime: 166 });
  await prowlarr.releases(query, [release("Дюна 2024 2160p WEB-DL HDR Ukr", "a")]);
  await prowlarr.releases(other, [release("Dune 2024 2160p BDRemux DV", "b"), release("Dune 2024 trailer", "c")]);

  await searchFor(USER_ID, query);

  await expect.poll(async () => (await sent()).join()).toContain(`Зрозумів, шукаю ${query}`);
  const card = async () => (await telegram.calls()).find((c) => c.method === "sendRichMessage" && String(c.body["text"]).includes(other));
  await expect.poll(card, { timeout: 20_000 }).toBeTruthy();
  const photo = (await card())!;
  const result = String(photo.body["text"]);
  expect(result).toContain("трейлери: 1");
  expect(result).toContain("Українською");
  expect(result).toContain("▶️ стрім");
  expect(result).not.toContain("slate · info");
  const labels = photo.body["reply_markup"].inline_keyboard.flat().map((b: { text: string }) => b.text);
  expect(labels).toEqual([expect.stringContaining("▶️ стрім"), "⏳ Чекати"]);
  expect(await acknowledgementEdits(query)).toEqual([]);

  const asked = (await prowlarr.requests()).filter((r) => r.query === query || r.query === other);
  // Обидві назви шукають одночасно, тож порядок запитів не гарантований.
  expect(asked.map((r) => r.query).sort()).toEqual([query, other].sort());
  for (const request of asked) {
    expect(request).toMatchObject({ type: "search", key: true, categories: ["2000", "5000", "3020"] });
  }
  // Назву шукали мовою запиту в фільмах і серіалах, другу мову взяли за id твору.
  // Стек спільний: запити за id 693134 лишились і від інших тестів, тож за id перевіряємо лише наявність.
  const jellyfinAsked = (await jellyfin.searches()).map(({ kind, name, language, tmdb }) => ({ kind, name, language, tmdb }));
  expect(jellyfinAsked.filter((r) => r.name === query)).toEqual(
    expect.arrayContaining([
      { kind: "Movie", name: query, language: "uk", tmdb: null },
      { kind: "Series", name: query, language: "uk", tmdb: null },
    ]),
  );
  expect(jellyfinAsked).toContainEqual({ kind: "Movie", name: null, language: "en", tmdb: "693134" });

  expectNoSecrets(await allSent());
  expectNoSecrets(logs());
  expect(logs()).not.toContain(query);
});

test("/find з назвою в чаті шукає назву без самої команди", async () => {
  const query = uniqueMarker("знайди");

  await searchFor(USER_ID, query);

  await expect.poll(async () => (await sent()).join()).toContain(`Зрозумів, шукаю ${query}`);
  // Пошук триває й далі: дочікуємось результату, щоб він не прийшов у чат наступного тесту.
  await expect.poll(async () => (await sent()).join(), { timeout: 20_000 }).toContain("Нічого не знайдено.");
});

test("Prowlarr відповідає 500 → зрозуміле повідомлення, без ключів і адрес", async () => {
  const query = uniqueMarker("збій");
  await prowlarr.fail(query, 500);
  await searchFor(USER_ID, query);
  await expect.poll(async () => (await sent()).join(), { timeout: 20_000 }).toContain("Prowlarr не відповідає");
  expect(await acknowledgementEdits(query)).toEqual([]);
  expectNoSecrets(await allSent());
  expectNoSecrets(logs());
});

test("Jellyfin відповідає 500 → пошук триває, у чаті попередження", async () => {
  const query = uniqueMarker("без-jellyfin");
  await jellyfin.title({ query, status: 500 });
  await prowlarr.releases(query, [release("Film 2024 1080p WEB-DL", "d")]);
  await searchFor(USER_ID, query);
  // «Каталог не відповідає» є вже в списку тайтлів; пошук за текстом пише його ще й у результаті.
  await expect.poll(async () => (await sent()).join(), { timeout: 20_000 }).toContain("Українською");
  expect((await sent()).join()).toContain("Каталог не відповідає: шукав лише твоєю назвою");
  expectNoSecrets(logs());
});

test("/find → «Що шукати?» → відповідь → результат новим повідомленням з кнопками", async () => {
  const query = uniqueMarker("дюна");
  await catalog.title({ query, id: 693134, title: query, poster_path: "/dune.jpg", runtime: 166 });
  await prowlarr.releases(query, [{
    title: "Дюна 2024 2160p WEB-DL HDR Ukr", indexer: "Toloka", size: 20 * 1024 ** 3, seeders: 120, leechers: 3,
    categories: [{ id: 2000 }], magnetUrl: `magnet:?xt=urn:btih:${"a".repeat(40)}`,
  }]);

  await telegram.say(USER_ID, "/find");
  const question = async () => (await telegram.calls()).find((c) => c.body["reply_markup"]?.force_reply);
  await expect.poll(question).toBeTruthy();
  await telegram.say(USER_ID, query, undefined, (await question())!.message_id);
  await pickFirst(USER_ID, await titleList(query));

  await expect.poll(async () => (await telegram.texts()).join()).toContain(`Зрозумів, шукаю ${query}`);
  const isResult = (c: { method: string; body: Record<string, any> }) =>
    c.method === "sendRichMessage" && !String(c.body["text"]).includes("Що саме шукаємо?");
  await expect.poll(async () => (await telegram.calls()).find(isResult), { timeout: 20_000 }).toBeTruthy();
  const calls = await telegram.calls();
  const acknowledged = calls.findIndex((c) => String(c.body["text"]).includes(`Зрозумів, шукаю ${query}`));
  const result = calls.findIndex(isResult);
  expect(result).toBeGreaterThan(acknowledged);
  expect(String(calls[result]!.body["text"])).toContain("Українською");
  const labels = calls[result]!.body["reply_markup"].inline_keyboard.flat().map((b: { text: string }) => b.text);
  expect(labels).toEqual([expect.stringContaining("▶️ стрім"), "⏳ Чекати"]);
  // Підтвердження лишається як було: результат його не переписує.
  const edits = calls.filter((c) => c.method.startsWith("editMessage") && c.message_id === calls[acknowledged]!.message_id);
  expect(edits).toEqual([]);
});
