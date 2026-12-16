import { expect, test } from "@playwright/test";

import {
  PROWLARR_API_KEY, prowlarr, serviceLog, telegram, TMDB_API_KEY, tmdb, uniqueMarker, USER_ID,
} from "../support/stack";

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
  magnetUrl: `http://prowlarr.internal/1/download?apikey=${PROWLARR_API_KEY}&link=${guid}`,
  ...extra,
});

/** Підписи й тексти, якими notificator змінив повідомлення. */
async function edits(): Promise<string[]> {
  return (await telegram.calls())
    .filter((call) => call.method === "editMessageCaption" || call.method === "editMessageText")
    .map((call) => String(call.body["caption"] ?? call.body["text"]));
}

const allSent = async () => JSON.stringify(await telegram.calls());
const logs = () => serviceLog("app") + serviceLog("worker");

function expectNoSecrets(text: string): void {
  expect(text).not.toContain(PROWLARR_API_KEY);
  expect(text).not.toContain(TMDB_API_KEY);
  expect(text).not.toContain("prowlarr.internal");
  expect(text).not.toContain("api_key=");
}

test("назва в чаті → «шукаю» з постером → той самий підпис стає результатом, шукали двома мовами", async () => {
  const query = uniqueMarker("дюна");
  const other = uniqueMarker("dune");
  await tmdb.title({ query, id: 693134, title: other, poster_path: "/dune.jpg", runtime: 166 });
  await prowlarr.releases(query, [release("Дюна 2024 2160p WEB-DL HDR Ukr", "a")]);
  await prowlarr.releases(other, [release("Dune 2024 2160p BDRemux DV", "b"), release("Dune 2024 trailer", "c")]);

  await telegram.say(USER_ID, query);

  await expect.poll(async () => (await telegram.calls()).find((c) => c.method === "sendPhoto")).toBeTruthy();
  const photo = (await telegram.calls()).find((c) => c.method === "sendPhoto")!;
  expect(photo.body["photo"]).toBe("https://image.tmdb.org/t/p/w500/dune.jpg");
  expect(String(photo.body["caption"])).toContain("🔎 шукаю …");

  await expect.poll(async () => (await edits()).join(), { timeout: 20_000 }).toContain("трейлери: 1");
  const [result] = await edits();
  expect(result).toContain("🟢 стрім");
  expect(result).toContain("20 ГБ");
  const edit = (await telegram.calls()).find((c) => c.method === "editMessageCaption")!;
  const labels = edit.body["reply_markup"].inline_keyboard.flat().map((b: { text: string }) => b.text);
  expect(labels).toEqual(["1", "2"]);

  const asked = (await prowlarr.requests()).filter((r) => r.query === query || r.query === other);
  expect(asked.map((r) => r.query)).toEqual([query, other]);
  expect(asked[0]).toMatchObject({ type: "search", key: true, categories: ["2000", "5000", "3020"] });
  expect((await tmdb.requests()).find((r) => r.query === query)).toMatchObject({ language: "en-US" });

  expectNoSecrets(await allSent());
  expectNoSecrets(logs());
  expect(logs()).not.toContain(query);
});

test("Prowlarr відповідає 500 → зрозуміле повідомлення, без ключів і адрес", async () => {
  const query = uniqueMarker("збій");
  await prowlarr.fail(query, 500);
  await telegram.say(USER_ID, query);
  await expect.poll(async () => (await edits()).join(), { timeout: 20_000 }).toContain("Prowlarr не відповідає");
  expectNoSecrets(await allSent());
  expectNoSecrets(logs());
});

test("TMDB відповідає 500 → пошук триває, у чаті попередження", async () => {
  const query = uniqueMarker("без-tmdb");
  await tmdb.title({ query, status: 500 });
  await prowlarr.releases(query, [release("Film 2024 1080p WEB-DL", "d")]);
  await telegram.say(USER_ID, query);
  await expect.poll(async () => (await edits()).join(), { timeout: 20_000 }).toContain("TMDB не відповідає");
  expect((await edits()).join()).toContain("20 ГБ");
  expectNoSecrets(logs());
});
