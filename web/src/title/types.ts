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

// Сезон активної роздачі й стеження slate за ним (`GET /board/titles/<id>`, `releases[].series`).
// `total` `null` — скільки серій має бути, невідомо; `new` — нових непереглянутих; `stale` — роздача не оновлюється;
// `watching` — стежимо; `can_watch` — стеження можна ввімкнути, а `reason` каже, чому ні (`magnet`, `own_torrent`,
// `complete`, `total_unknown`, `no_link`, `replaced`); `paused` — стежимо, а трекер вимкнено: перевірки стоять.
export type SeriesState = {
  season: number;
  have: number;
  total: number | null;
  new: number;
  stale: boolean;
  watching: boolean;
  can_watch: boolean;
  reason: string | null;
  paused: boolean;
};

// Найновіший перегляд; для серіалу ще сезон і остання додивлена серія.
export type LastPlayed = { at: string; season: number | null; episode: number | null };

// Скачування slate у qBittorrent: живі дані, не з журналу. `eta`: `null` — невідомо.
// `problem` — чому скачування зупинилось (`null` — усе гаразд).
export type Problem = { kind: "error" | "missing" | "stalled"; reason: string };
export type Download = { percent: number; speed: number; eta: number | null; remux: string | null; problem: Problem | null };

// Роздача, яку додали цим записом історії: `null` — невідомо.
export type HistoryRelease = {
  name: string | null;
  quality: string | null;
  size: number | null;
  tracker: string | null;
  seeders: number | null;
  audio_languages: string[] | null;
};
export type HistoryItem = { at: string; who: string | null; channel: string | null; method: "stream" | "download"; release?: HistoryRelease | null };

// Перегляди за версіями: `version` — яка роздача була активна в мить перегляду, `null` — версія невідома.
export type PlayVersion = { hash: string; name: string; quality: string; method: "stream" | "download"; replaced: boolean };
export type PlayView = { at: string; season: number | null; episode: number | null };
export type PlayGroup = { version: PlayVersion | null; views: PlayView[] };

export type Note = { text: string; revision: number };

export type FoundRow = { n: number; quality: string; ua: boolean; size: number; seeders: number | null };
// Знайдене з листа очікування: `id` — запис листа, за ним дії; `search` — видача пошуку (старі пропозиції її не мають).
export type Found = { id: string; rows: FoundRow[]; search?: SearchView | null };

// Запис автопошуку цього тайтла (`GET /board/titles/<id>`, `waits[]`; сервер віддає його з SL-253).
export type Wait = { id: string; season: number };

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
  kind: "movie" | "tv" | null;
  overview: string | null;
  genres: string[] | null;
  runtime_min: number | null;
  seasons: number | null;
  plays: PlayGroup[];
  waits?: Wait[];
};

// Відповідь GET /board/titles/<id>/play?release=<роздача>: `url` і `transcode` значущі лише для `ready`.
export type Play = {
  state: "ready" | "not_on_tv" | "not_seen" | "jellyfin_down";
  url: string | null;
  transcode: "no" | "yes" | "unknown";
  reasons: string[];
};
