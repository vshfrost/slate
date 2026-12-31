import type { Page } from "@playwright/test";

import type { CatalogTitle, Kind, Row, SearchView } from "../../../src/search/types";
import { expect, mockGet, type Responder } from "./test";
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

export const catalogTitle = (tmdb_id: number, kind: Kind, title: string, year: number | null, patch: Partial<CatalogTitle> = {}): CatalogTitle => ({
  tmdb_id,
  kind,
  title,
  year,
  poster: null,
  in_collection: false,
  in_waitlist: false,
  season: null,
  upcoming: false,
  expandable: false,
  ...patch,
});

export const SEASONS = "/board/catalog/seasons";

// Сезон серіалу окремим тайтлом: назва серіалу, номер і рік виходу сезону (null — дати нема).
export const seasonTitle = (tmdb_id: number, title: string, season: number, year: number | null, patch: Partial<CatalogTitle> = {}): CatalogTitle =>
  catalogTitle(tmdb_id, "tv", title, year, { season, upcoming: year === null, ...patch });

// Каталог тайтлів: список (той самий на кожен запит) чи свій відповідач.
export async function mockCatalog(page: Page, reply: CatalogTitle[] | Responder): Promise<void> {
  await mockCatalogPosters(page);
  await mockGet(page, CATALOG, (url) => (Array.isArray(reply) ? { json: { items: reply } } : reply(url)));
}

// Постери каталогу лежать у TMDB; тест віддає їм картинку 2×3 і нічого не качає з мережі.
export async function mockCatalogPosters(page: Page): Promise<void> {
  await page.route("https://image.tmdb.org/**", (route) =>
    route.fulfill({ contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" width="2" height="3"/>' }),
  );
}
