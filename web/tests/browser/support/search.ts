import type { Page } from "@playwright/test";

import type { Kind, Row, SearchView } from "../../../src/search/types";
import { expect, mockGet, type Reply, type Responder } from "./test";
import { mockWall } from "./wall";

export const GB = 1024 ** 3;

// Те, що видача версій (SL-246, SL-247) додає до рядка й до відповіді: `docs/new-ui/api.md`, «Видача версій».
export type Facts = {
  video: { codec: string | null; width: number | null; height: number | null; hdr: string | null } | null;
  audio: { language: string | null; title: string | null; channels: number | null; state: "confirmed" | "likely" | "unknown" }[];
  subtitles: { language: string | null; format: string | null }[];
};
export type Extra = {
  facts: Facts | null;
  episodes: { have: number; total: number | null; source: "files" | "name" } | null;
  languages: string[];
  language_state: "confirmed" | "likely" | "unknown" | null;
  tracker: string;
  page_url: string | null;
  speed_source: "measured" | "estimated" | null;
  measured_at: string | null;
  long_check: "idle" | "running" | "done" | "failed";
};
export type Version = Row & Extra;
export type Better = { n: number; reason_code: "no_space" | "downloads_down" | "unread"; reason: string; missing_bytes: number | null };
export type Recommendation = {
  n: number;
  action: "stream" | "download";
  reason_code: "speed_ok" | "download_better";
  reason: string;
  better: Better | null;
};
export type Found = SearchView & { hidden: { no_language: number; few_seeders: number }; versions: Version[]; recommendation: Recommendation | null };

export const row = (n: number, quality: string, source: string, patch: Partial<Version> = {}): Version => ({
  n,
  mark: null,
  quality,
  source,
  badge: null,
  best_download: false,
  action: "stream",
  reason: "стрім",
  warning: null,
  have_mbps: 150,
  need_mbps: 17.9,
  size: 20 * GB,
  added: null,
  title: null,
  checked: true,
  ua: true,
  facts: null,
  episodes: null,
  languages: ["uk"],
  language_state: "confirmed",
  tracker: "Toloka",
  page_url: null,
  speed_source: "measured",
  measured_at: null,
  long_check: "idle",
  ...patch,
});

// Видача за старою формою (`groups` і `best_download`) дає ті самі роздачі одним списком `versions` без поради:
// екран показує їх усі в «Усіх версіях». Нову форму задають через `versions` і `recommendation`.
const listed = (patch: Partial<Found>): Version[] => {
  const rows = (patch.groups ?? []).flatMap((group) => group.rows);
  const best = patch.best_download;
  return best != null && !rows.some((one) => one.n === best.n) ? [...rows, best] : rows;
};

export const searchView = (patch: Partial<Found> = {}): Found => ({
  id: "abc",
  query: "Дюна",
  title: "Дюна: Частина друга",
  year: 2024,
  poster: null,
  chosen: true,
  tmdb_id: 1,
  kind: "movie",
  season: null,
  space_left: 500 * GB,
  status: "ready",
  checked: 5,
  total: 5,
  message: null,
  notes: [],
  on_tv: null,
  groups: [],
  best_download: null,
  hidden: { no_language: 0, few_seeders: 0 },
  versions: listed(patch),
  recommendation: null,
  ...patch,
});

// Видача за новим контрактом: `versions` і `recommendation` (на `n` рядка версії).
export const advised = (n: number, action: "stream" | "download", reason: string, better: Better | null = null): Recommendation => ({
  n,
  action,
  reason_code: action === "stream" ? "speed_ok" : "download_better",
  reason,
  better,
});

// Порожня стіна. Напис з'являється після відповіді API, тож обробники сторінки вже стоять.
export async function openBoard(page: Page): Promise<void> {
  await mockWall(page, []);
  // Введення в полі пошуку читає й лист очікування.
  await mockGet(page, "/board/waitlist", { json: { items: [] } });
  await page.goto("/");
  await expect(page.getByRole("status")).toHaveText("Тут поки нічого немає");
}

export const CATALOG = "/board/catalog";

// Тайтл каталогу за `group=series`: серіал один раз, `seasons` — кількість сезонів (null — фільм чи невідомо).
export type CatalogTitle = {
  tmdb_id: number;
  kind: Kind;
  title: string;
  year: number | null;
  poster: string | null;
  in_collection: boolean;
  in_waitlist: boolean;
  seasons: number | null;
};

export const catalogTitle = (tmdb_id: number, kind: Kind, title: string, year: number | null, patch: Partial<CatalogTitle> = {}): CatalogTitle => ({
  tmdb_id,
  kind,
  title,
  year,
  poster: null,
  in_collection: false,
  in_waitlist: false,
  seasons: null,
  ...patch,
});

// Відповідь каталогу: `title` — запит без номера сезону, `season` — розпізнаний номер (null — нема).
export const found = (items: CatalogTitle[], season: number | null = null, title = ""): Reply => ({ json: { title, season, items } });

export const SEASONS = "/board/catalog/seasons";

// Сезон у сітці сезонів серіалу (`GET /board/catalog/seasons?group=series`).
export type SeasonRow = { season: number; episodes: number | null; upcoming: boolean; in_collection: boolean; in_waitlist: boolean };
export const seasonRow = (season: number, patch: Partial<SeasonRow> = {}): SeasonRow =>
  ({ season, episodes: 10, upcoming: false, in_collection: false, in_waitlist: false, ...patch });

// Сезони 1…count: усі вийшли й нічого в колекції нема.
export const seasonRows = (count: number, patch: Partial<SeasonRow> = {}): SeasonRow[] =>
  Array.from({ length: count }, (_, index) => seasonRow(index + 1, patch));

export async function mockSeasons(page: Page, rows: SeasonRow[], status: "ok" | "none" | "catalog_down" = "ok"): Promise<void> {
  await mockGet(page, SEASONS, { json: { status, items: rows } });
}

// Каталог тайтлів: список (той самий на кожен запит) чи свій відповідач.
export async function mockCatalog(page: Page, reply: CatalogTitle[] | Responder, season: number | null = null): Promise<void> {
  await mockCatalogPosters(page);
  await mockGet(page, CATALOG, (url) => (Array.isArray(reply) ? found(reply, season, url.searchParams.get("query") ?? "") : reply(url)));
}

// Постери каталогу лежать у TMDB; тест віддає їм картинку 2×3 і нічого не качає з мережі.
export async function mockCatalogPosters(page: Page): Promise<void> {
  await page.route("https://image.tmdb.org/**", (route) =>
    route.fulfill({ contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" width="2" height="3"/>' }),
  );
}

// Екран пошуку `/search`: область з назвою «Пошук» (не вікно), поле і збіги.
export const searchScreen = (page: Page) => page.getByRole("region", { name: "Пошук", exact: true });
export const searchField = (page: Page) => searchScreen(page).getByRole("textbox", { name: "Що шукати" });
