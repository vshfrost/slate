import type { Page } from "@playwright/test";

import type { Note, Play, Release, TitleCard } from "../../../src/title/types";
import { rendered } from "./page";
import { expect, mockGet, type Reply } from "./test";
import { mockPosters } from "./wall";

// Роздача без жодних даних про файл: усе невідомо.
export const bare = (patch: Partial<Release> = {}): Release => ({
  id: "h1",
  name: "Дюна",
  quality: null,
  audio_languages: null,
  video: null,
  audio: null,
  subtitles: null,
  duration: null,
  size: null,
  release_name: null,
  tracker: null,
  hash: "h1",
  seeders: null,
  leechers: null,
  advice: null,
  check: null,
  peak_mbps: null,
  average_mbps: null,
  download_seconds: null,
  download_complete: null,
  remux: null,
  series: null,
  streaming: false,
  kept: false,
  download: null,
  ...patch,
});

export const full = (patch: Partial<Release> = {}): Release =>
  bare({
    quality: "2160p",
    audio_languages: ["UA", "EN"],
    video: { codec: "hevc", width: 3840, height: 2160, hdr: "HDR10", frame_rate: 23.976, bitrate: 45_000_000 },
    audio: [
      { language: "UA", codec: "ac3", channels: 6, bitrate: 640_000, title: null, spatial: null },
      { language: "EN", codec: "truehd", channels: 8, bitrate: null, title: null, spatial: "Dolby Atmos" },
      { language: "DE", codec: "dts", channels: 8, bitrate: null, title: null, spatial: "DTS:X" },
    ],
    subtitles: [{ language: "UA", format: "srt", title: null }],
    duration: 9300,
    size: 58_000_000_000,
    release_name: "Dune.2021.2160p.UHD.BluRay",
    tracker: "Toloka",
    hash: "aa11",
    seeders: 12,
    leechers: 3,
    advice: "брати",
    check: "файл у порядку",
    peak_mbps: 41.5,
    average_mbps: 35.2,
    download_seconds: 5400,
    download_complete: true,
    remux: "clean",
    ...patch,
  });

export const cardOf = (patch: Partial<TitleCard> = {}): TitleCard => ({
  id: "t1",
  title: "Дюна",
  year: 2021,
  poster: "/works/t1/poster",
  available: true,
  downloading: null,
  watched: false,
  wishlist: false,
  origin: "slate",
  found: null,
  unavailable: [],
  releases: [full()],
  history: [{ at: "2026-01-01T12:00:00Z", who: "Влад", channel: "board", method: "stream" }],
  running: false,
  last_played: null,
  note: { text: "", revision: 0 },
  info_url: "https://www.themoviedb.org/movie/438631?language=uk-UA",
  kind: "movie",
  overview: "Юний Пол Атрід їде на пустельну планету Арракіс.",
  genres: ["Science Fiction", "Adventure"],
  runtime_min: 155,
  seasons: null,
  plays: [],
  ...patch,
});

export const JELLYFIN = "http://192.168.1.20:8096/web/#/details?id=movie-1";
export const ready = (patch: Partial<Play> = {}): Play => ({ state: "ready", url: JELLYFIN, transcode: "no", reasons: [], ...patch });

// Відповідь GET /board/titles/<id>/play?release=<роздача>.
export type PlayReply = (release: string) => Reply | Promise<Reply>;

// Картка тайтла, що є на телевізорі, питає про відтворення одразу: типово тайтл готовий, перекодування не потрібне.
export async function mockPlay(page: Page, card: TitleCard, reply: PlayReply = () => ({ json: ready() })): Promise<void> {
  await mockGet(page, `/board/titles/${card.id}/play`, (url) => reply(url.searchParams.get("release") ?? ""));
}

// Відкриває картку напряму за адресою й чекає, доки вона намалюється. `current` — що віддає кожне читання картки
// (типово та сама `card`), `play` — що відповідати про відтворення. Повертає адреси читань картки по порядку.
export async function openTitle(page: Page, card: TitleCard, current: () => TitleCard = () => card, play?: PlayReply): Promise<URL[]> {
  const reads: URL[] = [];
  await mockPosters(page);
  await mockPlay(page, card, play);
  await mockGet(page, `/board/titles/${card.id}`, (url) => {
    reads.push(url);
    return { json: current() };
  });
  await page.goto(`/title/${card.id}`);
  await expect(page.getByRole("heading", { level: 1, name: card.title })).toBeVisible();
  return reads;
}

// Наступне фонове оновлення борди (раз на 5 с). Спершу кадр: React уже виконав ефекти й поставив таймер.
export async function nextPoll(page: Page): Promise<void> {
  await rendered(page);
  await page.clock.runFor(5000);
}

// Нотатка тайтла. GET віддає `fresh`; PUT приймає надіслане з наступною ревізією, а `failures` по черзі
// задає коди відмов для перших збережень. Інший метод лишається непідміненим.
export async function mockNote(page: Page, card: TitleCard, { failures = [], fresh = card.note }: { failures?: number[]; fresh?: Note } = {}) {
  const puts: Note[] = [];
  const reads: string[] = [];
  const queue = [...failures];
  await page.route(
    (url) => url.pathname === `/board/titles/${card.id}/note`,
    async (route) => {
      const request = route.request();
      if (request.method() === "GET") {
        reads.push(request.url());
        return route.fulfill({ json: fresh });
      }
      if (request.method() !== "PUT") return route.fallback();
      const sent = request.postDataJSON() as Note;
      puts.push(sent);
      const status = queue.shift();
      if (status !== undefined) return route.fulfill({ status, json: { code: "x", message: "x", field_errors: [] } });
      return route.fulfill({ json: { text: sent.text, revision: sent.revision + 1 } });
    },
  );
  return { puts, reads };
}
