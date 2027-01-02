// Відповідь `GET /board/account` (app/infrastructure/http/board_account.py): токенів і ключів у ній нема.
export type Service = { id: string; name: string; description: string; url: string };

// Кнопка сервісу з борди (Prowlarr, qBittorrent): `available: false` — slate не знає його логіна, тоді `command` каже, що виконати на сервері.
export type ProwlarrButton = { available: boolean; command: string | null };
export type QBittorrentButton = ProwlarrButton;

export type Disk = { used_bytes: number; limit_bytes: number; free_bytes: number | null; available_bytes: number };

export type Telegram = {
  connected: boolean;
  group: string | null;
  bot: { name: string; username: string } | null;
  command: string | null;
};

export type Settings = {
  disabled_trackers: string[];
  wait_times: string[];
  series_times: string[];
  timezone: string;
  remux: boolean;
  remux_dv: boolean;
  download_limit_gb: number;
  tv_dolby_vision: boolean;
  tv_max_mbps: number;
  languages: string[];
  min_quality: string;
  screeners: boolean;
};

// Стан сервісу з проби на сервері; `label` — готовий текст («працює», «не відповідає»…), `advice` — що зробити, у `ok` — `null`.
export type ServiceStatus = { id: string; name: string; state: "ok" | "down" | "not_configured" | "login_required"; label: string; advice: string | null };

// Найближчі перевірки: час із зсувом зони з налаштувань, наприклад `2026-03-29T09:00:00+03:00`; `null` — час невідомий.
export type NextChecks = { waitlist: string | null; series: string | null };

export type Account = {
  version: string;
  services: Service[];
  prowlarr: ProwlarrButton;
  qbittorrent: QBittorrentButton;
  disk: Disk | null;
  telegram: Telegram;
  settings: Settings;
  statuses: ServiceStatus[];
  next_checks: NextChecks;
  problems: { service: string; text: string }[];
};

// Відповідь `GET` і `PUT /board/settings` (app/infrastructure/http/board_settings.py): `trackers: null` — Prowlarr не відповів.
export type SettingsData = { revision: string; settings: Settings; trackers: string[] | null };
