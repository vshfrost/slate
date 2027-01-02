import type { Page } from "@playwright/test";

import { spyFetch } from "./support/page";
import { catalogTitle, found, mockCatalog, mockSeasons, openBoard, searchField, searchScreen, searchView, seasonRow, seasonRows } from "./support/search";
import { seasonCell, seasonKeys } from "./support/series";
import { bodies, expect, mockGet, mockSend, test } from "./support/test";

// Екран пошуку: фільм, сезон серіалу, номер сезону в запиті, сітка сезонів, пам'ять ручного вибору, сезон, що ще не вийшов.

const DUNE = catalogTitle(22, "movie", "Дюна", 2021);
const ARCHIVE = catalogTitle(50, "tv", "Архів", 1990, { seasons: 145 });

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });

// Пошук стартує: POST /board/searches віддає id, видача `abc` готова. Повертає надіслані тіла.
async function startable(page: Page) {
  await mockGet(page, "/board/searches/abc", { json: searchView({ tmdb_id: 50, kind: "tv", season: 67 }) });
  return mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
}

// Екран пошуку з каталогом, що відповідає на будь-який запит однаково.
async function openSearch(page: Page, query: string, season: number | null, rows = seasonRows(145), status: "ok" | "none" | "catalog_down" = "ok") {
  await mockCatalog(page, [ARCHIVE], season);
  await mockSeasons(page, rows, status);
  await openBoard(page);
  await page.keyboard.press("Control+K");
  await searchField(page).fill(query);
  await expect(searchScreen(page).getByRole("option", { name: /Архів/ })).toBeVisible();
}

test.describe("фільм", () => {
  test("Enter одразу шле пошук версій, сезонів не питає", async ({ page }) => {
    const sent = await startable(page);
    await mockCatalog(page, [DUNE]);
    const calls = await spyFetch(page);
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await searchField(page).fill("Дюна");
    await expect(searchScreen(page).getByRole("option", { name: /Дюна/ })).toBeVisible();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Дюна", tmdb_id: 22, kind: "movie" }]);
    expect((await calls()).filter((call) => call.path === "/board/catalog/seasons")).toEqual([]);
  });
});

test.describe("номер сезону в запиті", () => {
  test("«Архів S67» → одразу версії сезону 67", async ({ page }) => {
    const sent = await startable(page);
    await openSearch(page, "Архів S67", 67);
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Архів", tmdb_id: 50, kind: "tv", season: 67 }]);
  });

  test("клік по серіалу з номером у запиті теж відкриває цей сезон, сітки нема", async ({ page }) => {
    const sent = await startable(page);
    await openSearch(page, "Архів 67 сезон", 67);
    await searchScreen(page).getByRole("option", { name: /Архів/ }).click();
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Архів", tmdb_id: 50, kind: "tv", season: 67 }]);
  });

  for (const [text, number] of [["Архів S200", 200], ["Архів 146 сезон", 146], ["Архів сезон 0", 0]] as const) {
    test(`«${text}» → пояснення з діапазоном від 1 до 145, інший сезон не відкрито`, async ({ page }) => {
      const sent = await startable(page);
      await openSearch(page, text, number);
      await page.keyboard.press("Enter");
      await expect(searchScreen(page).getByRole("alert")).toContainText(`Сезону ${String(number)} немає`);
      await expect(searchScreen(page).getByRole("alert")).toContainText("від 1 до 145");
      await expect(page).toHaveURL("/search");
      await expect(seasonKeys(page)).toHaveCount(0);
      expect(sent).toHaveLength(0);
    });
  }

  test("пояснення зникає, коли запит міняють", async ({ page }) => {
    await startable(page);
    await openSearch(page, "Архів S200", 200);
    await page.keyboard.press("Enter");
    await expect(searchScreen(page).getByRole("alert")).toBeVisible();
    await searchField(page).fill("Архів");
    await expect(searchScreen(page).getByRole("alert")).toHaveCount(0);
  });
});

test.describe("серіал без номера: сітка сезонів", () => {
  test("Enter показує сітку сезонів, пошук версій не стартує", async ({ page }) => {
    const sent = await startable(page);
    await openSearch(page, "Архів", null, seasonRows(5));
    await page.keyboard.press("Enter");
    await expect(seasonKeys(page)).toBeVisible();
    for (const n of [1, 2, 3, 4, 5]) await expect(seasonCell(page, n)).toBeVisible();
    await expect(page).toHaveURL("/search");
    expect(sent).toHaveLength(0);
  });

  test("сезон у сітці відкриває версії саме цього сезону", async ({ page }) => {
    const sent = await startable(page);
    await openSearch(page, "Архів", null, seasonRows(5));
    await searchScreen(page).getByRole("option", { name: /Архів/ }).click();
    await seasonCell(page, 3).click();
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Архів", tmdb_id: 50, kind: "tv", season: 3 }]);
  });

  test("145 сезонів: діапазони, сезон 67 лежить у 41–80", async ({ page }) => {
    const sent = await startable(page);
    await openSearch(page, "Архів", null);
    await page.keyboard.press("Enter");
    await expect(seasonKeys(page).getByRole("button", { name: "121–145" })).toHaveAttribute("aria-pressed", "true");
    await seasonKeys(page).getByRole("button", { name: "41–80" }).click();
    await seasonCell(page, 67).click();
    expect(bodies(sent)).toEqual([{ query: "Архів", tmdb_id: 50, kind: "tv", season: 67 }]);
  });

  test("позначки сітки: «У колекції», «Автопошук», «Ще не вийшов»", async ({ page }) => {
    await startable(page);
    const rows = [seasonRow(1, { in_collection: true }), seasonRow(2, { in_waitlist: true }), seasonRow(3, { upcoming: true }), seasonRow(4)];
    await openSearch(page, "Архів", null, rows);
    await page.keyboard.press("Enter");
    await expect(seasonCell(page, 1)).toHaveAccessibleName("Сезон 1 · У колекції");
    await expect(seasonCell(page, 2)).toHaveAccessibleName("Сезон 2 · В автопошуку");
    await expect(seasonCell(page, 3)).toHaveAccessibleName("Сезон 3 · Ще не вийшов");
    await expect(seasonCell(page, 4)).toHaveAccessibleName("Сезон 4");
  });

  test("з клавіатури: Enter на серіалі, стрілка в сітці, Enter відкриває сезон", async ({ page }) => {
    const sent = await startable(page);
    await openSearch(page, "Архів", null, seasonRows(5));
    await page.keyboard.press("Enter");
    await expect(seasonCell(page, 5)).toBeFocused();
    await page.keyboard.press("ArrowLeft");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Архів", tmdb_id: 50, kind: "tv", season: 4 }]);
  });

  test("Esc закриває розгорнуту сітку, а не екран", async ({ page }) => {
    await startable(page);
    await openSearch(page, "Архів", null, seasonRows(5));
    await page.keyboard.press("Enter");
    await expect(seasonCell(page, 5)).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL("/search");
    await expect(seasonCell(page, 5)).toHaveCount(0);
  });

  test("сезони ще вантажаться — видно «Завантажую сезони…», другий Enter нічого не робить", async ({ page }) => {
    const sent = await startable(page);
    let release: () => void = () => undefined;
    const slow = new Promise<void>((resolve) => { release = resolve; });
    await mockCatalog(page, [ARCHIVE]);
    await mockGet(page, "/board/catalog/seasons", async () => {
      await slow;
      return { json: { status: "ok", items: seasonRows(5) } };
    });
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await searchField(page).fill("Архів");
    await expect(searchScreen(page).getByRole("option", { name: /Архів/ })).toBeVisible();
    await page.keyboard.press("Enter");
    await expect(searchScreen(page).getByText("Завантажую сезони…")).toBeVisible();
    await page.keyboard.press("Enter");
    release();
    await expect(seasonKeys(page)).toBeVisible();
    expect(sent).toHaveLength(0);
  });

  test("каталог сезонів мовчить — текст помилки, «Шукати за текстом», сітки нема", async ({ page }) => {
    await startable(page);
    await openSearch(page, "Архів", null, [], "catalog_down");
    await page.keyboard.press("Enter");
    await expect(searchScreen(page).getByRole("alert")).toContainText("Не вдалося запитати каталог");
    await expect(searchScreen(page).getByRole("button", { name: "Шукати за текстом" })).toBeVisible();
    await expect(seasonKeys(page)).toHaveCount(0);
  });

  test("сезонів каталог не знає — пошук усіх сезонів, без номера", async ({ page }) => {
    const sent = await startable(page);
    await openSearch(page, "Архів", null, [], "none");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Архів", tmdb_id: 50, kind: "tv" }]);
  });
});

test.describe("вручну вибраний сезон", () => {
  test("той самий запит і серіал: наступний вибір відкриває його сезон без сітки", async ({ page }) => {
    const sent = await startable(page);
    await openSearch(page, "Архів", null, seasonRows(5));
    await page.keyboard.press("Enter");
    await seasonCell(page, 3).click();
    await expect(page).toHaveURL("/search/abc");
    await menu(page).getByRole("button", { name: /Назад/ }).click();
    await expect(page).toHaveURL("/search");
    await expect(searchField(page)).toHaveValue("Архів");
    await searchScreen(page).getByRole("option", { name: /Архів/ }).click();
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([
      { query: "Архів", tmdb_id: 50, kind: "tv", season: 3 },
      { query: "Архів", tmdb_id: 50, kind: "tv", season: 3 },
    ]);
  });

  test("памʼятається до закриття вкладки: після оновлення сторінки той самий запит відкриває той сезон", async ({ page }) => {
    const sent = await startable(page);
    await openSearch(page, "Архів", null, seasonRows(5));
    await page.keyboard.press("Enter");
    await seasonCell(page, 2).click();
    await expect(page).toHaveURL("/search/abc");
    await page.goto("/search");
    await searchField(page).fill("Архів");
    await expect(searchScreen(page).getByRole("option", { name: /Архів/ })).toBeVisible();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent).at(-1)).toEqual({ query: "Архів", tmdb_id: 50, kind: "tv", season: 2 });
  });

  test("інший запит про той самий серіал — знову сітка", async ({ page }) => {
    await startable(page);
    await openSearch(page, "Архів", null, seasonRows(5));
    await page.keyboard.press("Enter");
    await seasonCell(page, 3).click();
    await expect(page).toHaveURL("/search/abc");
    await page.goto("/search");
    await searchField(page).fill("Архів 1990");
    await expect(searchScreen(page).getByRole("option", { name: /Архів/ })).toBeVisible();
    await page.keyboard.press("Enter");
    await expect(seasonKeys(page)).toBeVisible();
  });

  test("явний номер у запиті важливіший за вибраний вручну", async ({ page }) => {
    const sent = await startable(page);
    await mockSeasons(page, seasonRows(5));
    let asked = 0;
    // Перша відповідь на «Архів S4» номера не розпізнала, друга розпізнала: вручну вибрано сезон 2, у запиті — 4.
    await mockCatalog(page, (url) => found([ARCHIVE], url.searchParams.get("query") === "Архів S4" && ++asked > 1 ? 4 : null, "Архів"));
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await searchField(page).fill("Архів S4");
    await page.keyboard.press("Enter");
    await seasonCell(page, 2).click();
    await expect(page).toHaveURL("/search/abc");
    await menu(page).getByRole("button", { name: /Назад/ }).click();
    await searchField(page).fill("Архів S");
    await expect(searchScreen(page).getByText("Шукаємо в каталозі…")).toBeVisible();
    await expect(searchScreen(page).getByText("Шукаємо в каталозі…")).toHaveCount(0);
    await searchField(page).fill("Архів S4");
    await expect(searchScreen(page).getByText("Сезон 4", { exact: false })).toBeVisible();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent).at(-1)).toEqual({ query: "Архів", tmdb_id: 50, kind: "tv", season: 4 });
  });
});

test.describe("сезон ще не вийшов", () => {
  const rows = [seasonRow(1), seasonRow(2), seasonRow(3, { upcoming: true, episodes: null })];

  test("явний номер: замість версій пропонують автопошук, пошук не стартує", async ({ page }) => {
    const sent = await startable(page);
    await openSearch(page, "Архів S3", 3, rows);
    await page.keyboard.press("Enter");
    await expect(searchScreen(page).getByText("Сезон 3 ще не вийшов", { exact: false })).toBeVisible();
    await expect(searchScreen(page).getByRole("button", { name: "Автопошук" })).toBeVisible();
    await expect(page).toHaveURL("/search");
    expect(sent).toHaveLength(0);
  });

  test("вибір такого сезону в сітці — те саме", async ({ page }) => {
    const sent = await startable(page);
    await openSearch(page, "Архів", null, rows);
    await page.keyboard.press("Enter");
    await seasonCell(page, 3).click();
    await expect(searchScreen(page).getByText("Сезон 3 ще не вийшов", { exact: false })).toBeVisible();
    expect(sent).toHaveLength(0);
  });

  test("«Автопошук» ставить серіал у лист очікування з номером сезону й каже про це", async ({ page }) => {
    await startable(page);
    const added = await mockSend(page, "POST", "/board/waitlist", { status: 200, json: { status: "added", message: null } });
    await openSearch(page, "Архів S3", 3, rows);
    await page.keyboard.press("Enter");
    await searchScreen(page).getByRole("button", { name: "Автопошук" }).click();
    await expect(searchScreen(page).getByText("Додано в автопошук")).toBeVisible();
    expect(bodies(added)).toEqual([{ query: "Архів", tmdb_id: 50, kind: "tv", season: 3 }]);
  });

  test("сезон уже в автопошуку — це сказано, а не пропонують знову", async ({ page }) => {
    await startable(page);
    await openSearch(page, "Архів S3", 3, [seasonRow(1), seasonRow(2), seasonRow(3, { upcoming: true, in_waitlist: true })]);
    await page.keyboard.press("Enter");
    await expect(searchScreen(page).getByText("Сезон 3 уже в автопошуку")).toBeVisible();
    await expect(searchScreen(page).getByRole("button", { name: "Автопошук" })).toHaveCount(0);
  });
});
