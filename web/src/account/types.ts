// Відповідь `GET /board/account` (app/infrastructure/http/board_account.py): токенів і ключів у ній нема.
export type Service = { id: string; name: string; description: string; url: string };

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
};

export type Account = {
  version: string;
  services: Service[];
  disk: Disk | null;
  telegram: Telegram;
  settings: Settings;
  problems: { service: string; text: string }[];
};
