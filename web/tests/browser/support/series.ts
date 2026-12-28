import type { Page } from "@playwright/test";

import type { Release, SeriesState, TitleCard } from "../../../src/title/types";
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

export const seasonKey = (page: Page, n: number) => page.getByRole("button", { name: `Сезон ${String(n)}`, exact: true });
export const seasonKeys = (page: Page) => page.getByRole("group", { name: "Сезони", exact: true });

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
