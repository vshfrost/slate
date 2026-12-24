import { expect, test } from "@playwright/test";

import { API_URL, FAKE_TORRSERVER_URL, jellyfin, uniqueMarker } from "../support/stack";

const jellyfinBase = `http://${new URL(API_URL).hostname}:8096`;

type Wall = { items: { id: string; title: string }[] };
type Play = { state: string; url: string | null; transcode: string; reasons: string[] };

/** Торент у TorrServer без журналу slate: тайтл на стіні й доступний; повертає id тайтла й hash. */
async function onTv(request: import("@playwright/test").APIRequestContext, title: string) {
  const hash = [...uniqueMarker("h")].map((c) => c.charCodeAt(0).toString(16)).join("").padEnd(40, "0").slice(0, 40);
  await fetch(`${FAKE_TORRSERVER_URL}/torrents`, { method: "POST", body: JSON.stringify({ action: "add", hash, title }) });
  const wall = (await (await request.get("/board/titles?limit=200")).json()) as Wall;
  const found = wall.items.find((item) => item.title.includes(title));
  expect(found, `тайтл «${title}» на стіні`).toBeDefined();
  return { id: found?.id ?? "", hash };
}
const play = async (request: import("@playwright/test").APIRequestContext, id: string, hash: string) => {
  const response = await request.get(`/board/titles/${id}/play`, { params: { release: hash } });
  expect(response.status()).toBe(200);
  return (await response.json()) as Play;
};

test("Jellyfin бачить тайтл, перекодування не потрібне → посилання без причин", async ({ request }) => {
  const title = uniqueMarker("Film");
  const { id, hash } = await onTv(request, title);
  await jellyfin.item({ id: `movie-${hash}`, type: "Movie", source: `http://tv.lan/stream?link=${hash}&index=1&play` });
  const answer = await play(request, id, hash);
  expect(answer).toEqual({ state: "ready", url: `${jellyfinBase}/web/#/details?id=movie-${hash}`, transcode: "no", reasons: [] });
});

test("перекодування потрібне → причини; Jellyfin питають з профілем браузера й доріжкою звуку", async ({ request }) => {
  const title = uniqueMarker("Film");
  const { id, hash } = await onTv(request, title);
  const item = `movie-${hash}`;
  await jellyfin.item({
    id: item,
    type: "Movie",
    source: `http://tv.lan/stream?link=${hash}&index=1&play`,
    playback: { reasons: ["VideoCodecNotSupported", "AudioCodecNotSupported"] },
  });
  const answer = await play(request, id, hash);
  expect(answer.transcode).toBe("yes");
  expect(answer.reasons).toEqual(["браузер не вміє відео цього кодека", "браузер не вміє звук цього кодека"]);
  const asked = (await jellyfin.playbackInfos()).filter((info) => info.id === item);
  expect(asked.map((info) => info.audioStreamIndex)).toEqual([null, 1]);
  expect(asked.every((info) => info.profile && info.userId === "user-tv")).toBe(true);
});

test("серія з роздачі → посилання на серіал, перекодування питаємо про серію", async ({ request }) => {
  const title = uniqueMarker("Show");
  const { id, hash } = await onTv(request, title);
  await jellyfin.item({ id: `series-${hash}`, type: "Series" });
  await jellyfin.item({ id: `ep-${hash}`, type: "Episode", seriesId: `series-${hash}`, source: `http://tv.lan/stream?link=${hash}&index=1&play` });
  const answer = await play(request, id, hash);
  expect(answer.url).toBe(`${jellyfinBase}/web/#/details?id=series-${hash}`);
  expect(answer.transcode).toBe("no");
});

test("Jellyfin ще не бачить тайтл → not_seen без посилання", async ({ request }) => {
  const title = uniqueMarker("Film");
  const { id, hash } = await onTv(request, title);
  expect(await play(request, id, hash)).toEqual({ state: "not_seen", url: null, transcode: "unknown", reasons: [] });
});
