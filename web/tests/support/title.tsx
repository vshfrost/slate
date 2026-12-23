import { render } from "@testing-library/react";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { vi } from "vitest";

import { routes } from "../../src/routes";

export type Track = { language: string | null; codec: string | null; channels: number | null; bitrate: number | null; title: string | null; spatial: string | null };
export type Release = {
  id: string;
  name: string;
  quality: string | null;
  audio_languages: string[] | null;
  video: { codec: string | null; width: number | null; height: number | null; hdr: string | null; frame_rate: number | null; bitrate: number | null } | null;
  audio: Track[] | null;
  subtitles: { language: string | null; format: string | null; title: string | null }[] | null;
  duration: number | null;
  size: number | null;
  release_name: string | null;
  tracker: string | null;
  hash: string;
  seeders: number | null;
  leechers: number | null;
  advice: string | null;
  check: string | null;
  peak_mbps: number | null;
  average_mbps: number | null;
  download_seconds: number | null;
  download_complete: boolean | null;
  remux: string | null;
};
export type HistoryItem = { at: string; who: string | null; channel: string | null; method: "stream" | "download" };
export type TitleCard = {
  id: string;
  title: string;
  year: number | null;
  poster: string | null;
  available: boolean;
  downloading: number | null;
  watched: boolean;
  origin: "slate" | "outside" | "watched";
  unavailable: string[];
  releases: Release[];
  history: HistoryItem[];
  info_url: string;
};
// Відповідь GET /board/titles/<id>/play?release=<роздача>.
export type Play = {
  state: "ready" | "not_on_tv" | "not_seen" | "jellyfin_down";
  url: string | null;
  transcode: "no" | "yes" | "unknown";
  reasons: string[];
};
export const JELLYFIN = "http://192.168.1.20:8096/web/#/details?id=movie-1";
export const ready = (patch: Partial<Play> = {}): Play => ({ state: "ready", url: JELLYFIN, transcode: "no", reasons: [], ...patch });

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
  origin: "slate",
  unavailable: [],
  releases: [full()],
  history: [{ at: "2026-01-01T12:00:00Z", who: "Влад", channel: "board", method: "stream" }],
  info_url: "https://www.themoviedb.org/movie/438631?language=uk-UA",
  ...patch,
});

export const json = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

export const requests: URL[] = [];
export type Responder = (url: URL) => Response | Promise<Response>;

// Відкриває борду за адресою; мережа підмінена відповідачем.
export function openAt(path: string, responder: Responder) {
  requests.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | URL | Request) => {
      const raw = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const url = new URL(raw, "http://slate.test");
      requests.push(url);
      return responder(url);
    }),
  );
  return render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: [path] })} />);
}

// Відповідач, що знає стіну з одним тайтлом і його картку.
export const board =
  (card: TitleCard, play: Play | ((release: string) => Play | Response) = ready()): Responder =>
  (url) => {
    if (url.pathname === `/board/titles/${card.id}/play`) {
      const answer = typeof play === "function" ? play(url.searchParams.get("release") ?? "") : play;
      return answer instanceof Response ? answer : json(answer);
    }
    if (url.pathname === "/board/titles") {
      const item = { id: card.id, title: card.title, year: card.year, poster: "/works/t1/poster?size=small", available: card.available, downloading: card.downloading, watched: card.watched };
      return json({ items: [item], total: 1, unavailable: [] });
    }
    if (url.pathname === `/board/titles/${card.id}`) return json(card);
    return json({}, 404);
  };
