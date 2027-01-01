import type { Page } from "@playwright/test";

import type { Release, SeriesState, TitleCard } from "../../../src/title/types";
import { expect } from "./test";
import { cardOf, full } from "./title";

// Сезон роздачі: стан стеження, з якого вирішують «Стежити», «Припинити стеження» й час перевірки.
export const state = (patch: Partial<SeriesState> = {}): SeriesState =>
  ({ season: 1, have: 5, total: 10, new: 0, stale: false, watching: false, can_watch: true, reason: null, paused: false, ...patch });

// Роздача сезону `n`: свій id, hash і трекер, щоб було видно, яка роздача показана.
export const season = (n: number, series: Partial<SeriesState> = {}, patch: Partial<Release> = {}): Release =>
  full({ id: `rel${String(n)}`, hash: `hash${String(n)}`, tracker: `Трекер ${String(n)}`, series: state({ season: n, ...series }), ...patch });

// Серіал із роздачами. Каталог каже «Серіал», тривалості в нього нема.
export const tvCard = (releases: Release[], patch: Partial<TitleCard> = {}): TitleCard =>
  cardOf({ kind: "tv", runtime_min: null, seasons: releases.length, info_url: "https://www.themoviedb.org/tv/1399?language=uk-UA", releases, ...patch });

// Вибір сезону в картці: рядок «‹ Сезон N ›», що розгортається в сітку.
export const seasonKeys = (page: Page) => page.getByRole("group", { name: "Сезони", exact: true });
export const seasonToggle = (page: Page) => seasonKeys(page).locator("[aria-expanded]");
export const seasonCell = (page: Page, n: number) => seasonKeys(page).locator(`[data-season="${String(n)}"]`);
export const prevSeason = (page: Page) => seasonKeys(page).getByRole("button", { name: "Попередній сезон", exact: true });
export const nextSeason = (page: Page) => seasonKeys(page).getByRole("button", { name: "Наступний сезон", exact: true });

export const openGrid = async (page: Page): Promise<void> => {
  await expect(seasonToggle(page)).toBeVisible();
  if ((await seasonToggle(page).getAttribute("aria-expanded")) !== "true") await seasonToggle(page).click();
};

// Сезон обирають у сітці: розгорнути, якщо згорнута, і натиснути клітинку.
export const pickSeason = async (page: Page, n: number): Promise<void> => {
  await openGrid(page);
  await seasonCell(page, n).click();
};

// Картка серіалу з сезонами 1…count, у кожного своя роздача.
export const manySeasons = (count: number, patch: Partial<TitleCard> = {}): TitleCard =>
  tvCard(Array.from({ length: count }, (_, index) => season(index + 1)), { seasons: count, ...patch });

export const SIZES = [
  { name: "834×1194", width: 834, height: 1194 },
  { name: "1194×834", width: 1194, height: 834 },
  { name: "1440×900", width: 1440, height: 900 },
  { name: "2560×1440", width: 2560, height: 1440 },
] as const;

// На скільки пікселів сторінка чи картка ширші за вікно.
export const overflow = (page: Page) =>
  page.evaluate(() => ({
    page: document.documentElement.scrollWidth - window.innerWidth,
    card: (document.querySelector(".title-card")?.scrollWidth ?? 0) - (document.querySelector(".title-card")?.clientWidth ?? 0),
  }));
