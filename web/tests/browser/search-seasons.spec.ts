import { catalogTitle, mockCatalog, mockCatalogPosters, openBoard, searchField, searchScreen, searchView, seasonRows, mockSeasons } from "./support/search";
import { seasonCell } from "./support/series";
import { bodies, expect, mockGet, mockSend, test } from "./support/test";

// Сезон серіалу з екрана пошуку: видача вибраного сезону й серіал без відомих сезонів. Сітка сезонів — search-season-pick.spec.ts.

const POSTER = "https://image.tmdb.org/t/p/w500/rm.jpg";
const SERIES = catalogTitle(44, "tv", "Рік та Морті", 2013, { poster: POSTER, seasons: 9 });

test.describe("сезон, вибраний у сітці", () => {
  test("видача цього сезону: постер, назва й «Сезон 9»", async ({ page }) => {
    await mockCatalogPosters(page);
    await mockCatalog(page, [SERIES]);
    await mockSeasons(page, seasonRows(9));
    await mockGet(page, "/board/searches/abc", {
      json: searchView({ title: "Рік та Морті", query: "Рік та Морті", year: 2026, poster: POSTER, tmdb_id: 44, kind: "tv", season: 9, status: "searching", checked: 0, total: 0 }),
    });
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await searchField(page).fill("Рік та Морті");
    await searchScreen(page).getByRole("option", { name: /Рік та Морті/ }).click();
    await seasonCell(page, 9).click();
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Рік та Морті", tmdb_id: 44, kind: "tv", season: 9 }]);
    const results = page.getByRole("dialog", { name: "Рік та Морті" });
    await expect(results.getByRole("heading", { name: "Рік та Морті" })).toBeVisible();
    await expect(results.locator("img").first()).toHaveAttribute("src", POSTER);
    await expect(results.getByText("Сезон 9", { exact: true })).toBeVisible();
  });
});

test.describe("сезони невідомі", () => {
  test("каталог не знає сезонів: вибір серіалу запускає пошук за всіма сезонами, без сезону в запиті", async ({ page }) => {
    await mockCatalogPosters(page);
    await mockCatalog(page, [catalogTitle(44, "tv", "Рік та Морті", 2013, { poster: POSTER })]);
    await mockSeasons(page, [], "none");
    await mockGet(page, "/board/searches/abc", { json: searchView({ title: "Рік та Морті", tmdb_id: 44, kind: "tv", season: null }) });
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await searchField(page).fill("Рік та Морті");
    await searchScreen(page).getByRole("option", { name: /Рік та Морті/ }).click();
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
