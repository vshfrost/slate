import type { Page } from "@playwright/test";

import type { Kind, Row, SearchView } from "../../../src/search/types";
import { expect, mockGet, type Reply, type Responder } from "./test";
import { mockWall } from "./wall";

export const GB = 1024 ** 3;

export const row = (n: number, quality: string, source: string, patch: Partial<Row> = {}): Row => ({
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
  ...patch,
});

export const searchView = (patch: Partial<SearchView> = {}): SearchView => ({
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
  ...patch,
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
