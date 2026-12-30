import { createHash } from "node:crypto";

import { expect } from "@playwright/test";

import { catalog, PROWLARR_API_KEY, prowlarr, telegram, torrserver, USER_ID } from "./stack";
import { searchFor } from "./chat";

const text = (body: Record<string, any>) => String(body["caption"] ?? body["text"] ?? "");
const calls = async (method: RegExp, fragment: string) =>
  (await telegram.calls()).filter((call) => method.test(call.method) && text(call.body).includes(fragment));
const wait = { timeout: 30_000 };

/** hash .torrent фейкового Prowlarr з таким імʼям усередині. */
export const hashOf = (name: string) =>
  createHash("sha1").update(`d6:lengthi1e4:name${Buffer.byteLength(name)}:${name}e`).digest("hex");

export const episode = (id: string, n: number, fileId: number) => ({ id: fileId, path: `Show/${id}.S01E0${n}.mkv`, length: 1000 });

/** Ставить на стрім неповний серіал `id` (2 серії з 10) з роздачею `release` і чекає, доки slate візьме його під нагляд. */
export async function streamIncompleteSeries(id: string, release: string): Promise<void> {
  const hash = hashOf(release);
  await torrserver.files(hash, [episode(id, 1, 1), episode(id, 2, 2)]);
  await catalog.title({
    query: id, id: Number.parseInt(hash.slice(0, 7), 16), title: id, media_type: "tv", runtime: 0,
    names: { "uk-UA": id, "en-US": id }, release_date: "2021-09-15", seasons: [{ season_number: 1, episode_count: 10 }],
  });
  await prowlarr.torrent(id, release);
  await prowlarr.releases(id, [{
    title: `${id} S01 2021 1080p WEB-DL Ukr`, indexer: "Toloka", size: 1024 ** 3, seeders: 120, leechers: 3,
    categories: [{ id: 5000 }], infoHash: hash,
    downloadUrl: `http://fake-prowlarr:9696/1/download?apikey=${PROWLARR_API_KEY}&link=${id}`,
  }]);

  await searchFor(USER_ID, id);
  const result = async () => (await calls(/^(send|editMessage)/, "Українською")).filter((call) => text(call.body).includes(id));
  await expect.poll(async () => (await result()).length, wait).toBeGreaterThan(0);
  await telegram.pressWith(USER_ID, (await result()).at(-1)!, "▶️");
  const watched = async () => (await calls(/^editMessage/, "📺 серіал неповний (2 з 10)")).filter((call) => text(call.body).includes(id));
  await expect.poll(async () => (await watched()).length, wait).toBeGreaterThan(0);
}
