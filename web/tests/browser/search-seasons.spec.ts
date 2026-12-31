import type { Page } from "@playwright/test";

import { catalogTitle, mockCatalog, mockCatalogPosters, openBoard, SEASONS, searchView, seasonTitle } from "./support/search";
import { bodies, expect, mockGet, mockSend, test } from "./support/test";

// Сезони серіалу окремими тайтлами в пошуку: вибір сезону запускає пошук одразу, нерозкритий серіал спершу показує сезони.

const POSTER = "https://image.tmdb.org/t/p/w500/rm.jpg";
const S9 = seasonTitle(44, "Рік та Морті", 9, 2026, { poster: POSTER, in_waitlist: false });
const S8 = seasonTitle(44, "Рік та Морті", 8, 2025, { poster: POSTER, in_collection: true });
const S10 = seasonTitle(44, "Рік та Морті", 10, null, { poster: POSTER, in_waitlist: true });
const SEASON_LIST = [S9, S8, S10];
const SERIES = catalogTitle(44, "tv", "Рік та Морті", 2013, { poster: POSTER, expandable: true });
const DUNE = catalogTitle(22, "movie", "Дюна", 2021, { poster: POSTER });

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const panel = (page: Page) => page.getByRole("dialog", { name: "Пошук", exact: true });
const field = (page: Page) => panel(page).getByRole("textbox", { name: "Що шукати" });
const option = (page: Page, name: RegExp | string) => panel(page).getByRole("option", { name });
const results = (page: Page) => page.getByRole("dialog", { name: "Рік та Морті" });

async function openPicker(page: Page, titles = SEASON_LIST): Promise<void> {
  await mockCatalogPosters(page);
  await mockCatalog(page, titles);
  await openBoard(page);
  await menu(page).getByRole("button", { name: "Пошук" }).click();
  await expect(field(page)).toBeFocused();
  await field(page).fill("Рік та Морті");
  await expect(panel(page).getByRole("option").first()).toBeVisible();
}

const started = (page: Page, season: number | null) =>
  mockGet(page, "/board/searches/abc", {
    json: searchView({ title: "Рік та Морті", query: "Рік та Морті", year: 2026, poster: POSTER, tmdb_id: 44, kind: "tv", season, status: "searching", checked: 0, total: 0 }),
  });

test.describe("сезони у списку", () => {
  test("кожен сезон — тайтл із назвою, номером і роком; без дати — без року; «У колекції», «В очікуванні» й «Ще не вийшов» видно", async ({ page }) => {
    await openPicker(page);
    await expect(panel(page).getByRole("option")).toHaveCount(3);
    await expect(option(page, /Сезон 9/)).toContainText("Рік та Морті");
    await expect(option(page, /Сезон 9/)).toContainText("Сезон 9 · 2026");
    await expect(option(page, /Сезон 9/)).not.toContainText("Ще не вийшов");
    await expect(option(page, /Сезон 8/)).toContainText("У колекції");
    await expect(option(page, /Сезон 10/)).toContainText("Ще не вийшов");
    await expect(option(page, /Сезон 10/)).toContainText("В очікуванні");
    await expect(option(page, /Сезон 10/)).not.toContainText("2026");
  });

  test("клік по сезону одразу запускає пошук цього сезону й відкриває його сторінку з постером, назвою й сезоном", async ({ page }) => {
    await started(page, 9);
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await openPicker(page);
    await option(page, /Сезон 9/).click();
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Рік та Морті", tmdb_id: 44, kind: "tv", season: 9 }]);
    await expect(results(page).getByRole("heading", { name: "Рік та Морті" })).toBeVisible();
    await expect(results(page).locator("img").first()).toHaveAttribute("src", POSTER);
    await expect(results(page).getByText("Сезон 9", { exact: true })).toBeVisible();
  });

  test("Enter вибирає виділений сезон; сезон, що ще не вийшов, вибрати можна", async ({ page }) => {
    await started(page, 10);
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await openPicker(page);
    await page.keyboard.press("ArrowUp");
    await expect(option(page, /Сезон 10/)).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Рік та Морті", tmdb_id: 44, kind: "tv", season: 10 }]);
  });

  test("сезони гортаються стрілками, фокус лишається в полі", async ({ page }) => {
    await openPicker(page);
    await expect(option(page, /Сезон 9/)).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("ArrowDown");
    await expect(option(page, /Сезон 8/)).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("ArrowDown");
    await expect(option(page, /Сезон 10/)).toHaveAttribute("aria-selected", "true");
    await expect(field(page)).toBeFocused();
    await expect(field(page)).toHaveAttribute("aria-activedescendant", /s10$/);
  });

  test("ключі сезонів одного серіалу не збігаються", async ({ page }) => {
    await openPicker(page);
    const ids = await panel(page).getByRole("option").evaluateAll((nodes) => nodes.map((node) => node.id));
    expect(new Set(ids).size).toBe(3);
  });

  test("фільм і сезон поруч: фільм шле запит без сезону", async ({ page }) => {
    await mockGet(page, "/board/searches/abc", { json: searchView() });
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await openPicker(page, [DUNE, S9]);
    await option(page, /Дюна/).click();
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Дюна", tmdb_id: 22, kind: "movie" }]);
  });
});

test.describe("нерозкритий серіал", () => {
  test("вибір показує його сезони, пошук не стартує; «Назад» повертає попередній список", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await mockGet(page, SEASONS, (url) => {
      expect(url.searchParams.get("tmdb_id")).toBe("44");
      return { json: { items: SEASON_LIST } };
    });
    await openPicker(page, [SERIES, DUNE]);
    await option(page, /Рік та Морті/).click();
    await expect(option(page, /Сезон 9/)).toBeVisible();
    await expect(panel(page).getByRole("option")).toHaveCount(3);
    expect(sent).toHaveLength(0);
    await panel(page).getByRole("button", { name: "Назад до списку" }).click();
    await expect(panel(page).getByRole("option")).toHaveCount(2);
    await expect(option(page, /Дюна/)).toBeVisible();
    await expect(option(page, /Рік та Морті/)).toBeVisible();
  });

  test("Enter на нерозкритому серіалі теж лише розкриває його", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await mockGet(page, SEASONS, { json: { items: SEASON_LIST } });
    await openPicker(page, [SERIES, DUNE]);
    await page.keyboard.press("Enter");
    await expect(option(page, /Сезон 9/)).toBeVisible();
    expect(sent).toHaveLength(0);
  });

  test("сезони розкритого серіалу вибираються, як і в основному списку", async ({ page }) => {
    await started(page, 8);
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await mockGet(page, SEASONS, { json: { items: SEASON_LIST } });
    await openPicker(page, [SERIES]);
    await option(page, /Рік та Морті/).click();
    await option(page, /Сезон 8/).click();
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Рік та Морті", tmdb_id: 44, kind: "tv", season: 8 }]);
  });

  test("сезони ще завантажуються — видно завантаження, а другий вибір нічого не запускає", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => { release = resolve; });
    let asked = 0;
    await mockGet(page, SEASONS, async () => {
      asked += 1;
      await gate;
      return { json: { items: SEASON_LIST } };
    });
    await openPicker(page, [SERIES, DUNE]);
    await option(page, /Рік та Морті/).click();
    await expect(panel(page).getByText("Завантажую сезони…")).toBeVisible();
    await option(page, /Рік та Морті/).click({ force: true });
    await page.keyboard.press("Enter");
    await option(page, /Дюна/).click({ force: true });
    release();
    await expect(option(page, /Сезон 9/)).toBeVisible();
    expect(asked).toBe(1);
    expect(sent).toHaveLength(0);
  });

  test("сезони не завантажились — текст помилки, «Назад» на місці", async ({ page }) => {
    await mockGet(page, SEASONS, { status: 503, json: { code: "catalog_unavailable", message: "Каталог не відповідає. Спробуй пізніше." } });
    await openPicker(page, [SERIES]);
    await option(page, /Рік та Морті/).click();
    await expect(panel(page).getByRole("alert")).toContainText("Каталог не відповідає. Спробуй пізніше.");
    await panel(page).getByRole("button", { name: "Назад до списку" }).click();
    await expect(option(page, /Рік та Морті/)).toBeVisible();
  });
});

test.describe("сезони невідомі", () => {
  const WHOLE = catalogTitle(44, "tv", "Рік та Морті", 2013, { poster: POSTER });

  test("серіал одним тайтлом: вибір запускає пошук за всіма сезонами, без сезону в запиті", async ({ page }) => {
    await started(page, null);
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await openPicker(page, [WHOLE, DUNE]);
    await expect(panel(page).getByRole("option")).toHaveCount(2);
    await option(page, /Рік та Морті/).click();
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Рік та Морті", tmdb_id: 44, kind: "tv" }]);
  });

  test("сторінка пошуку без сезону пише «Усі сезони», стрілок сезону нема", async ({ page }) => {
    await mockGet(page, "/board/searches/abc", {
      json: searchView({ title: "Рік та Морті", query: "Рік та Морті", year: 2013, tmdb_id: 44, kind: "tv", season: null, status: "ready" }),
    });
    await page.goto("/search/abc");
    const group = page.getByRole("dialog", { name: "Рік та Морті" }).getByRole("group", { name: "Сезон" });
    await expect(group.getByText("Усі сезони", { exact: true })).toBeVisible();
    await expect(group.getByText("Сезон визначається")).toHaveCount(0);
    await expect(group.getByRole("button")).toHaveCount(0);
  });
});
