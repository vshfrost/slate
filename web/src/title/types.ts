import type { SearchView } from "../search/types";

// Відповідь GET /board/titles/<id>: `null` — невідомо, `[]` — перевірено й нічого нема.
export type Video = { codec: string | null; width: number | null; height: number | null; hdr: string | null; frame_rate: number | null; bitrate: number | null };
export type Track = { language: string | null; codec: string | null; channels: number | null; bitrate: number | null; title: string | null; spatial: string | null };
export type Subtitle = { language: string | null; format: string | null; title: string | null };

export type Release = {
  id: string;
  name: string;
  quality: string | null;
  audio_languages: string[] | null;
  video: Video | null;
  audio: Track[] | null;
  subtitles: Subtitle[] | null;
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
  series: SeriesState | null;
  streaming: boolean;
  kept: boolean;
  replaced?: boolean;
  download: Download | null;
};

// Стеження slate за сезоном: `new` — нових непереглянутих серій, `stale` — роздача не оновлюється.
export type SeriesState = { season: number; have: number; total: number; new: number; stale: boolean };

// Найновіший перегляд; для серіалу ще сезон і остання додивлена серія.
export type LastPlayed = { at: string; season: number | null; episode: number | null };

// Скачування slate у qBittorrent: живі дані, не з журналу. `eta`: `null` — невідомо.
export type Download = { percent: number; speed: number; eta: number | null; remux: string | null };

export type HistoryItem = { at: string; who: string | null; channel: string | null; method: "stream" | "download" };

export type Note = { text: string; revision: number };

export type FoundRow = { n: number; quality: string; ua: boolean; size: number; seeders: number | null };
// Знайдене з листа очікування: `id` — запис листа, за ним дії; `search` — видача пошуку (старі пропозиції її не мають).
export type Found = { id: string; rows: FoundRow[]; search?: SearchView | null };

export type TitleCard = {
  id: string;
  title: string;
  year: number | null;
  poster: string | null;
  available: boolean;
  downloading: number | null;
  watched: boolean;
  wishlist: boolean;
  origin: "slate" | "outside" | "watched" | "found";
  found: Found | null;
  unavailable: string[];
  releases: Release[];
  history: HistoryItem[];
  running: boolean;
  last_played: LastPlayed | null;
  note: Note;
  info_url: string;
};

// Відповідь GET /board/titles/<id>/play?release=<роздача>: `url` і `transcode` значущі лише для `ready`.
export type Play = {
  state: "ready" | "not_on_tv" | "not_seen" | "jellyfin_down";
  url: string | null;
  transcode: "no" | "yes" | "unknown";
  reasons: string[];
};
