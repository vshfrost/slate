import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import {
  hasButton, PROWLARR_API_KEY, prowlarr, qbittorrent, serviceLog, telegram, catalog, torrserver, uniqueMarker, USER_ID,
} from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

const text = (body: Record<string, any>) => String(body["caption"] ?? body["text"] ?? "");
const calls = async (method: RegExp, fragment: string) =>
  (await telegram.calls()).filter((call) => method.test(call.method) && text(call.body).includes(fragment));
const wait = { timeout: 30_000 };

async function search(releases: Record<string, unknown>[]) {
  const query = uniqueMarker("перевірка");
  await catalog.title({ query, id: 1, title: query, runtime: 100 });
  // Роздачу з чужою назвою пошук відсіює, тож назва твору стоїть першою.
  await prowlarr.releases(query, releases.map((r) => ({ ...r, title: `${query} / ${r.title}` })));
  await telegram.say(USER_ID, query);
  // Правки результату саме цього пошуку: notificator може донести правку попереднього тесту вже після reset.
  const results = async (fragment: string) =>
    (await calls(/^(send|editMessage)/, fragment)).filter((call) => text(call.body).includes(query));
  await expect.poll(async () => (await results("Українською")).length, wait).toBeGreaterThan(0);
  return results;
}

const release = (title: string, extra: Record<string, unknown>) => ({
  title, indexer: "Toloka", size: 1024 ** 3, seeders: 120, leechers: 3, categories: [{ id: 2000 }], ...extra,
});

test("роздача перевіряється сама, картка й «Перевірити» читають файл із TorrServer, тимчасовий торент прибрано", async () => {
  const id = uniqueMarker("torrent");
  const title = `Film ${id} 2024 1080p WEB-DL Ukr`;
  // .torrent-лінк Prowlarr без infoHash: hash рахує slate, а ключ додає сам.
  const found = await search([release(title, { downloadUrl: `http://fake-prowlarr:9696/1/download?apikey=${PROWLARR_API_KEY}&link=${id}` })]);
  await expect.poll(async () => (await found("▶️ стрім")).length, wait).toBeGreaterThan(0);

  await telegram.press(USER_ID, (await found("▶️ стрім")).at(-1)!, "1");
  const cards = async () => (await calls(/^send/, title)).filter((call) => hasButton(call, "🔎 Перевірити"));
  await expect.poll(async () => (await cards()).length, wait).toBe(1);
  const [card] = await cards();
  expect(text(card!.body)).toContain("Роздільність: 1080p");

  await telegram.press(USER_ID, card!, "🔎 Перевірити");
  await expect.poll(async () => (await calls(/^editMessage/, "Аудіо: #1 aac ukr «Dub»")).length, wait).toBeGreaterThan(0);
  const [report] = await calls(/^editMessage/, "Аудіо: #1 aac ukr «Dub»");
  expect(text(report!.body)).toContain("✅ стрім ок");
  expect(text(report!.body)).toContain("Відео: #0 h264");

  const info = `d6:lengthi1e4:name${Buffer.byteLength(`${id}.mkv`)}:${id}.mkve`;
  const hash = createHash("sha1").update(info).digest("hex");
  const mine = async () => (await torrserver.requests()).filter((r) => r.hash === hash);
  await expect.poll(async () => (await mine()).filter((r) => r.action === "rem").length, wait).toBe(2);
  const uploads = (await mine()).filter((r) => r.action === "upload");
  expect(uploads.map((r) => [r.title, r.save])).toEqual([["slate-check", false], ["slate-check", false]]);

  expect(JSON.stringify(await telegram.calls())).not.toContain(PROWLARR_API_KEY);
  expect(serviceLog("app") + serviceLog("worker")).not.toContain(PROWLARR_API_KEY);
});

test("magnet-роздача перевіряється без збереження в TorrServer; скачане в qBittorrent позначене", async () => {
  const hash = createHash("sha1").update(uniqueMarker("magnet")).digest("hex");
  await qbittorrent.torrent(hash, 0.42);
  const found = await search([release("Film 2024 1080p WEB-DL", { magnetUrl: `magnet:?xt=urn:btih:${hash}`, infoHash: hash })]);

  await expect.poll(async () => (await found("▶️ стрім")).length, wait).toBeGreaterThan(0);
  await telegram.press(USER_ID, (await found("▶️ стрім")).at(-1)!, "1");
  await expect.poll(async () => (await found("Роздільність: 1080p")).length, wait).toBe(1);
  expect(text((await found("Роздільність: 1080p"))[0]!.body)).toContain("✅ качається 42%");
  const mine = (await torrserver.requests()).filter((r) => r.hash === hash);
  // Замір швидкості: прогрів буфера й запити стану — між списком файлів і прибиранням.
  const actions = mine.map((r) => r.action);
  expect(actions).toContain("preload");
  expect(actions).toContain("get");
  expect(actions.filter((a) => a !== "preload" && a !== "get")).toEqual(["add", "stat", "rem"]);
  expect(mine[0]!.save).toBe(false);
});
