import { execFileSync } from "node:child_process";
import { randomInt, randomUUID } from "node:crypto";

// Адреси E2E-стека з infra/compose.e2e.yaml: порти опубліковані лише на 127.0.0.1 у діапазоні 18000-18999.
export const API_URL = process.env["SLATE_E2E_API_URL"] ?? "http://127.0.0.1:18000";
export const FAKE_TELEGRAM_URL = process.env["SLATE_E2E_TELEGRAM_URL"] ?? "http://127.0.0.1:18081";

export const FAKE_PROWLARR_URL = process.env["SLATE_E2E_PROWLARR_URL"] ?? "http://127.0.0.1:18082";
// Проксі Prowlarr з борди (SLATE_PROWLARR_PROXY_PORT) і веб-вхід фейкового Prowlarr.
export const PROWLARR_PROXY_URL = process.env["SLATE_E2E_PROWLARR_PROXY_URL"] ?? "http://127.0.0.1:18089";
export const PROWLARR_LOGIN_PASSWORD = "e2e-fake-prowlarr-login";
export const FAKE_TORRSERVER_URL = process.env["SLATE_E2E_TORRSERVER_URL"] ?? "http://127.0.0.1:18084";
// Проксі qBittorrent з борди (SLATE_QBIT_PROXY_PORT) і пароль slate у фейковому qBittorrent.
export const QBIT_PROXY_URL = process.env["SLATE_E2E_QBIT_PROXY_URL"] ?? "http://127.0.0.1:18090";
export const QBIT_LOGIN_PASSWORD = "e2e-fake-qbit-password";
export const FAKE_QBIT_URL = process.env["SLATE_E2E_QBIT_URL"] ?? "http://127.0.0.1:18085";
export const FAKE_TVMAZE_URL = process.env["SLATE_E2E_TVMAZE_URL"] ?? "http://127.0.0.1:18087";
export const FAKE_JELLYFIN_URL = process.env["SLATE_E2E_JELLYFIN_URL"] ?? "http://127.0.0.1:18086";
export const FAKE_WIKIDATA_URL = process.env["SLATE_E2E_WIKIDATA_URL"] ?? "http://127.0.0.1:18088";
// Тестові ключі з infra/e2e.env (не секрети).
export const PROWLARR_API_KEY = "e2e-fake-prowlarr-key";
export const JELLYFIN_API_KEY = "e2e-fake-jellyfin-key";

// Заголовок сліду запиту; значення має відповідати app/infrastructure/http/correlation.py.
export const CORRELATION_HEADER = "x-correlation-id";

// Тестові значення з infra/e2e.env (не секрети).
export const TELEGRAM_BOT_TOKEN = process.env["FAKE_TELEGRAM_TOKEN"] ?? "e2e-fake-bot-token";
// Секрет вебхука Jellyfin з infra/e2e.env (SLATE_JELLYFIN_WEBHOOK_SECRET).
export const JELLYFIN_WEBHOOK_SECRET = process.env["SLATE_JELLYFIN_WEBHOOK_SECRET"] ?? "e2e-jellyfin-webhook-secret";
export const BUILD_VERSION = process.env["SLATE_VERSION"] ?? "e2e-build-7";
export const CHAT_ID = Number(process.env["FAKE_TELEGRAM_CHAT_ID"] ?? "-100777");

// Користувачі з SLATE_BOOTSTRAP_USERS в infra/e2e.env.
export const ADMIN_ID = 1001;
export const USER_ID = 1002;
/** Id людини, якої в базі ще нема: стек живе між прогонами, тож щоразу новий. */
export const newUserId = () => randomInt(1_000_000, 1_000_000_000);
/** Id твору, якого ще не було (за ним кешується тривалість): вище за id з hash (28 біт), у межах int32. */
export const newTmdbId = () => randomInt(300_000_000, 2_000_000_000);

export const bearer = (token: string) => ({ Authorization: `Bearer ${token}` });

/**
 * Неповторний рядок без цифр: для тексту, якого не має бути в лозі, і для назв творів та файлів.
 * Цифри випадкового UUID застосунок читає як рік чи номер частини («…bbc4» → частина 4) і відсіює роздачу.
 */
export const uniqueMarker = (prefix: string) =>
  `${prefix}-${randomUUID().replaceAll("-", "").replace(/\d/g, (digit) => "ghijklmnop"[Number(digit)]!)}`;

export type TelegramCall = { method: string; body: Record<string, any>; message_id?: number };

/** Чи є під повідомленням кнопка `label`: так картку роздачі не сплутати з видачею, де є та сама назва. */
export const hasButton = (call: TelegramCall, label: string): boolean =>
  (call.body["reply_markup"]?.inline_keyboard ?? []).flat().some((button: { text: string }) => button.text === label);

/** Фейковий Telegram (e2e/fakes/fake-telegram.mjs): людина пише в чат, тест читає відповіді бота. */
export const telegram = {
  async reset(): Promise<void> {
    await fetch(`${FAKE_TELEGRAM_URL}/__requests`, { method: "DELETE" });
  },
  async say(userId: number, text: string, name?: string, replyTo?: number): Promise<void> {
    const response = await fetch(`${FAKE_TELEGRAM_URL}/__say`, {
      method: "POST",
      body: JSON.stringify({ user_id: userId, name, text, reply_to: replyTo }),
    });
    if (!response.ok) throw new Error(`fake telegram: ${response.status}`);
  },
  /** Натискає кнопку `label` під повідомленням, яким був виклик `call`. */
  async press(userId: number, call: TelegramCall, label: string, name?: string): Promise<void> {
    const buttons: { text: string; callback_data: string }[] = call.body["reply_markup"].inline_keyboard.flat();
    const button = buttons.find((b) => b.text === label);
    if (!button) throw new Error(`нема кнопки ${label}`);
    await control(`${FAKE_TELEGRAM_URL}/__press`, { user_id: userId, name, message_id: call.message_id, data: button.callback_data });
  },
  /** Натискає першу кнопку, у підписі якої є `fragment` (у картці пошуку підписи несуть назву якості: «4K · ▶️ стрім»). */
  async pressWith(userId: number, call: TelegramCall, fragment: string, name?: string): Promise<void> {
    const buttons: { text: string; callback_data: string }[] = call.body["reply_markup"].inline_keyboard.flat();
    const button = buttons.find((b) => b.text.includes(fragment));
    if (!button) throw new Error(`нема кнопки з ${fragment}`);
    await control(`${FAKE_TELEGRAM_URL}/__press`, { user_id: userId, name, message_id: call.message_id, data: button.callback_data });
  },
  async calls(): Promise<TelegramCall[]> {
    const response = await fetch(`${FAKE_TELEGRAM_URL}/__requests`);
    return ((await response.json()) as { requests: TelegramCall[] }).requests;
  },
  /** Тексти повідомлень (sendMessage, підписи sendPhoto), які бот надіслав у чат. */
  async texts(): Promise<string[]> {
    return (await telegram.calls())
      .filter((call) => call.method === "sendMessage" || call.method === "sendRichMessage" || call.method === "sendPhoto")
      .map((call) => String(call.body["text"] ?? call.body["caption"] ?? ""));
  },
};

async function control(url: string, body?: unknown): Promise<any> {
  const response = await fetch(url, body === undefined ? {} : { method: "POST", body: JSON.stringify(body) });
  if (!response.ok) throw new Error(`fake: ${response.status}`);
  return response.json();
}

/** Фейковий Prowlarr (e2e/fakes/): тест задає, що вони віддають, і читає запити застосунку. */
export const prowlarr = {
  releases: (query: string, releases: unknown[]) => control(`${FAKE_PROWLARR_URL}/__releases`, { query, releases }),
  torrent: (link: string, name: string) => control(`${FAKE_PROWLARR_URL}/__torrents`, { link, name }),
  fail: (query: string, status: number) => control(`${FAKE_PROWLARR_URL}/__releases`, { query, status }),
  requests: async (): Promise<{ query: string; categories: string[]; type: string; key: boolean }[]> =>
    (await control(`${FAKE_PROWLARR_URL}/__requests`)).requests,
};
/** Твір для пошуку: назву, постер і id віддає фейковий Jellyfin, тривалість фільму — фейковий Wikidata, серіал (`seasons`) з сезонами й тривалістю серії — фейковий TVmaze. */
export const catalog = {
  title: async (title: Record<string, unknown>) => {
    await control(`${FAKE_JELLYFIN_URL}/__titles`, title);
    if (!title["seasons"] && title["media_type"] !== "tv") await control(`${FAKE_WIKIDATA_URL}/__titles`, title);
    if (title["seasons"]) await control(`${FAKE_TVMAZE_URL}/__titles`, title);
  },
};

/** Фейковий Wikidata: `silent` — не відповідає на запит про цей твір. */
export const wikidata = {
  silent: (id: number) => control(`${FAKE_WIKIDATA_URL}/__titles`, { id, silent: true }),
  requests: async (): Promise<{ imdb: string; userAgent: string }[]> =>
    (await control(`${FAKE_WIKIDATA_URL}/__requests`)).requests,
};

/** Фейкові TorrServer і qBittorrent (e2e/fakes/). */
export const torrserver = {
  /** Прибирає торенти, позначки й журнал викликів. */
  reset: async (): Promise<void> => void (await fetch(`${FAKE_TORRSERVER_URL}/__requests`, { method: "DELETE" })),
  requests: async (): Promise<{ action: string; hash: string; title: string; save: boolean }[]> =>
    (await control(`${FAKE_TORRSERVER_URL}/__requests`)).requests,
  files: (hash: string, files: { id: number; path: string; length: number }[]) =>
    control(`${FAKE_TORRSERVER_URL}/__files`, { hash, files }),
  view: async (hash: string, fileIndex: number): Promise<void> => {
    await fetch(`${FAKE_TORRSERVER_URL}/viewed`, { method: "POST", body: JSON.stringify({ action: "set", hash, file_index: fileIndex }) });
  },
  viewed: async (hash: string): Promise<number[]> =>
    (await control(`${FAKE_TORRSERVER_URL}/viewed`, { action: "list", hash })).map((m: { file_index: number }) => m.file_index),
  titles: async (): Promise<Record<string, string>> =>
    Object.fromEntries(
      (await control(`${FAKE_TORRSERVER_URL}/torrents`, { action: "list" })).map((t: { hash: string; title: string }) => [t.hash, t.title]),
    ),
};
export const jellyfin = {
  refreshes: async (): Promise<number> => (await control(`${FAKE_JELLYFIN_URL}/__requests`)).refreshes,
  sessions: async (): Promise<number> => (await control(`${FAKE_JELLYFIN_URL}/__requests`)).sessions,
  title: (title: Record<string, unknown>) => control(`${FAKE_JELLYFIN_URL}/__titles`, title),
  /** Предмет Jellyfin для кнопки «Відтворити»: `source` — адреса потоку `.strm`, `playback.reasons` — коди перекодування. */
  item: (item: Record<string, unknown>) => control(`${FAKE_JELLYFIN_URL}/__items`, item),
  playbackInfos: async (): Promise<{ id: string; userId: string | null; audioStreamIndex: number | null; profile: boolean }[]> =>
    (await control(`${FAKE_JELLYFIN_URL}/__requests`)).playbackInfos,
  searches: async (): Promise<{ kind: string; name: string | null; language: string; tmdb: string | null }[]> =>
    (await control(`${FAKE_JELLYFIN_URL}/__requests`)).searches,
};
export const qbittorrent = {
  torrent: (hash: string, progress: number, more: Record<string, unknown> = {}) =>
    control(`${FAKE_QBIT_URL}/__torrents`, { hash, progress, ...more }),
  reset: async (): Promise<void> => void (await fetch(`${FAKE_QBIT_URL}/__requests`, { method: "DELETE" })),
  state: async (): Promise<{ added: Record<string, string>[]; deleted: Record<string, string>[]; stopped: string[] }> =>
    control(`${FAKE_QBIT_URL}/__requests`),
};

export const composeArgs = [
  "compose", "-p", "slate-e2e",
  "-f", "../infra/compose.yaml", "-f", "../infra/compose.e2e.yaml",
  "--env-file", "../infra/e2e.env",
];

/** Лог сервісу стека (запускається з каталогу e2e/). */
export function serviceLog(service: "app" | "worker" | "telegram"): string {
  // Лог росте весь прогін: типовий буфер execFileSync — 1 МіБ, понад нього виклик падає.
  return execFileSync("docker", [...composeArgs, "logs", "--no-color", service], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
}

/** Назви запущених сервісів стека. */
export function runningServices(): string[] {
  return execFileSync("docker", [...composeArgs, "ps", "--services"], { encoding: "utf8" }).split("\n").filter(Boolean);
}

// Процес app, на відміну від worker і telegram, запущений без e2e/telegram/run.py, тож адресу Bot API
// кожен скрипт підміняє сам: жоден тест не має дійти до справжнього api.telegram.org.
const FAKE_BOT_API = `import os
from infrastructure.telegram import api
api.API_URL = os.environ["E2E_TELEGRAM_API"]
`;

/** Виконує Python у контейнері app з його оточенням і налаштуваннями; код іде в stdin. */
export function runInApp(script: string): { ok: boolean; output: string } {
  try {
    const output = execFileSync("docker", [...composeArgs, "exec", "-T", "app", "python", "-"], {
      input: FAKE_BOT_API + script,
      encoding: "utf8",
    });
    return { ok: true, output };
  } catch (error) {
    const failed = error as { stdout?: string; stderr?: string };
    return { ok: false, output: `${failed.stdout ?? ""}${failed.stderr ?? ""}` };
  }
}

/** Кладе файл з e2e/ у теку скачувань контейнера worker. */
export function putDownload(source: string, name: string): void {
  execFileSync("docker", [...composeArgs, "cp", source, `worker:/downloads/${name}`]);
}

/** Чи `moov` стоїть перед `mdat` у файлі теки скачувань; і які файли там лежать. */
export function downloadedMp4(name: string): { moovFirst: boolean; files: string[] } {
  const script = `
import pathlib
data = pathlib.Path("/downloads/${name}").read_bytes()
print(int(data.find(b"moov") < data.find(b"mdat")))
print(*[p.name for p in pathlib.Path("/downloads").iterdir()], sep="\\n")
`;
  const output = execFileSync("docker", [...composeArgs, "exec", "-T", "worker", "python", "-c", script], { encoding: "utf8" });
  const [first, ...files] = output.trim().split("\n");
  return { moovFirst: first === "1", files };
}

/** Файли теки `.strm` у контейнері worker: шлях від кореня → вміст. */
export function strmFiles(): Record<string, string> {
  const script = "find . -type f -name '*.strm' | sort | while read -r f; do printf '%s\\t%s\\n' \"${f#./}\" \"$(cat \"$f\")\"; done";
  const output = execFileSync("docker", [...composeArgs, "exec", "-T", "-w", "/strm", "worker", "sh", "-c", script], { encoding: "utf8" });
  return Object.fromEntries(output.split("\n").filter(Boolean).map((line) => line.split("\t") as [string, string]));
}

export type PlayedRow = {
  kind: string; title: string; year: number | null; season: number | null; last_episode: number | null; played_at: string;
};

/** Записи історії переглянутого з Jellyfin з такою назвою (читає базу з контейнера app). */
export function playedRows(title: string): PlayedRow[] {
  const script = `
import json, os
import psycopg

url = os.environ["SLATE_DATABASE_URL"].replace("+psycopg", "")
with psycopg.connect(url) as conn:
    rows = conn.execute(
        "SELECT kind, title, year, season, last_episode, played_at FROM played WHERE title = %s ORDER BY season NULLS FIRST, played_at",
        (${JSON.stringify(title)},),
    ).fetchall()
print(json.dumps([dict(zip(["kind", "title", "year", "season", "last_episode", "played_at"], row[:5] + (row[5].isoformat(),))) for row in rows]))
`;
  const result = runInApp(script);
  if (!result.ok) throw new Error(`не вдалося прочитати історію: ${result.output}`);
  return JSON.parse(result.output.trim().split("\n").at(-1)!) as PlayedRow[];
}

/** `bootstrap.import_legacy` у worker (там тека `.strm`) з порожньою історією; повертає звіт. */
export function importWithoutHistory(): string {
  const script = "mkdir -p /tmp/legacy && echo '| Дата |' > /tmp/legacy/watched.md && python -m bootstrap.import_legacy /tmp/legacy";
  return execFileSync("docker", [...composeArgs, "exec", "-T", "worker", "sh", "-c", script], { encoding: "utf8" });
}
