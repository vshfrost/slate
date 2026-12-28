// Відповіді API файлу .torrent (app/infrastructure/http/torrent_files.py, docs/torrent-file.md).
export type Stage = "connecting" | "measuring" | "reading" | "ready" | "unmeasured" | "failed" | "chosen" | "expired";

export type Action = "stream" | "download" | "auto";

export type TorrentWork = { tmdb_id: number; kind: "movie" | "tv"; title: string; year: number | null; poster: string | null };

export type TorrentView = {
  id: string;
  name: string;
  size: number;
  files: { path: string; size: number }[];
  fits: boolean;
  owned: string | null;
  work: TorrentWork | null;
  doubt: boolean;
  options: TorrentWork[];
  stage: Stage;
  measured_mbps: number | null;
  bitrate_mbps: number | null;
  advice: string | null;
  why: string | null;
  reason: string | null;
  choice: "stream" | "download" | null;
  auto: boolean;
  note: string | null;
  short: number | null; // скільки байт бракує на диску
  card: string | null; // id картки тайтла, коли роздача вже є
  replaces: boolean; // у твору є активна версія, яку нова замінить
};
