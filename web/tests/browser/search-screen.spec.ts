import type { Locator, Page } from "@playwright/test";

import { spyFetch } from "./support/page";
import { catalogTitle, found, mockCatalog, mockCatalogPosters, openBoard } from "./support/search";
import { css, near, px } from "./support/look";
import { expect, mockGet, test } from "./support/test";
import { item, mockWall } from "./support/wall";

// Пошук тайтлів на весь екран за макетом docs/web-board («Пошук і вибір роздачі»): тло, поле, підказка клавіш, стани.
// Числа — обчислені стилі при 1440×900, допуск ±2 px. Ряд постерів і клавіатура — search-row.spec.ts.

const DUNE = catalogTitle(22, "movie", "Дюна", 2021);
const PROPHECY = catalogTitle(33, "tv", "Дюна: Пророцтво", 2024);

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const panel = (page: Page) => page.getByRole("region", { name: "Пошук", exact: true });
const field = (page: Page) => panel(page).getByRole("textbox", { name: "Що шукати" });
const spot = (page: Page) => field(page).locator("xpath=..");
const textSearch = (page: Page) => panel(page).getByRole("button", { name: "Шукати за текстом" });
const retry = (page: Page) => panel(page).getByRole("button", { name: "Повторити" });

async function openSearch(page: Page, titles = [DUNE, PROPHECY]): Promise<void> {
  await mockCatalog(page, titles);
  await openBoard(page);
  await page.keyboard.press("Control+K");
  await expect(field(page)).toBeFocused();
}

const bounds = async (locator: Locator) => {
  const found = await locator.boundingBox();
  if (found === null) throw new Error("елемента нема на сторінці");
  return found;
};

test.describe("екран пошуку", () => {
  for (const [name, open] of [
    ["⌘K", (page: Page) => page.keyboard.press("Meta+K")],
    ["Ctrl+K", (page: Page) => page.keyboard.press("Control+K")],
    ["лупа в меню", (page: Page) => menu(page).getByRole("link", { name: "Пошук", exact: true }).click()],
  ] as const) {
    test(`${name} відкриває екран на всю площу з тлом #19191c, а не вікно`, async ({ page }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openBoard(page);
      await open(page);
      await expect(panel(page)).toBeVisible();
      expect(await bounds(panel(page))).toMatchObject({ x: 0, y: 0, width: 1440, height: 900 });
      const behind = await page.evaluate(() => {
        const found = document.elementFromPoint(20, 880);
        return found === null ? null : getComputedStyle(found).backgroundColor;
      });
      expect(behind).toBe("rgb(25, 25, 28)");
    });
  }

  test("поле: 760×86, радіус 100 px, скло, посередині, верх на 227 px", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openSearch(page);
    const found = await bounds(spot(page));
    near(found.width, 760);
    near(found.height, 86);
    near(found.x + found.width / 2, 720);
    near(found.y, 227);
    const look = await css(spot(page), ["border-top-left-radius", "backdrop-filter"]);
    expect(px(look["border-top-left-radius"])).toBe(100);
    expect(look["backdrop-filter"]).toContain("blur");
  });

  test("праворуч у полі підказка клавіш: Ctrl K на Windows і Linux", async ({ page }) => {
    await openSearch(page);
    await expect(spot(page).locator("kbd")).toHaveText(["Ctrl", "K"]);
    const hint = await bounds(spot(page).locator("kbd").last());
    const wrap = await bounds(spot(page));
    expect(hint.x).toBeGreaterThan(wrap.x + wrap.width / 2);
  });

  test.describe("на Mac", () => {
    test.use({ userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36" });
    test("підказка клавіш — ⌘ K", async ({ page }) => {
      await openSearch(page);
      await expect(spot(page).locator("kbd")).toHaveText(["⌘", "K"]);
    });
  });
});

test.describe("Esc у мить появи екрана", () => {
  test("екран закрито, адреса «/», фокус на посиланні «Пошук» у меню", async ({ page }) => {
    await openBoard(page);
    const lens = menu(page).getByRole("link", { name: "Пошук", exact: true });
    await lens.focus();
    // Escape шле сама сторінка, щойно екран стає частиною DOM: клавіша з тесту так рано не встигає.
    await page.evaluate(() => {
      const watcher = new MutationObserver(() => {
        if (document.querySelector('section[aria-label="Пошук"]') === null) return;
        watcher.disconnect();
        document.activeElement?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
        document.body.dataset["escaped"] = "true";
      });
      watcher.observe(document.body, { childList: true, subtree: true });
    });
    await page.keyboard.press("Enter");
    await expect(page.locator("body")).toHaveAttribute("data-escaped", "true");
    await expect(panel(page)).toHaveCount(0);
    await expect(page).toHaveURL("/");
    await expect(lens).toBeFocused();
  });
});

test.describe("стани екрана", () => {
  test("запиту нема — під полем «Знайди фільм або серіал», 18,7 px", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openSearch(page);
    const hint = panel(page).getByText("Знайди фільм або серіал", { exact: true });
    await expect(hint).toBeVisible();
    near(px((await css(hint, ["font-size"]))["font-size"]), 18.7);
    const under = await bounds(hint);
    const wrap = await bounds(spot(page));
    expect(under.y).toBeGreaterThanOrEqual(wrap.y + wrap.height);
  });

  test("поки каталог відповідає — хвилі, а напис про порожній запит зникає", async ({ page }) => {
    let release: () => void = () => undefined;
    const slow = new Promise<void>((resolve) => { release = resolve; });
    await mockCatalog(page, async () => {
      await slow;
      return found([DUNE]);
    });
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await expect(panel(page).locator("[data-waves]")).toHaveCount(0);
    await field(page).fill("Дюна");
    await expect(panel(page).locator("[data-waves]")).toBeVisible();
    await expect(panel(page).getByText("Знайди фільм або серіал")).toHaveCount(0);
    release();
    await expect(panel(page).getByRole("option")).toHaveCount(1);
    await expect(panel(page).locator("[data-waves]")).toHaveCount(0);
  });

  test("збігів нема — «Шукати за текстом» і «Повторити» на цьому ж екрані; «Повторити» питає каталог знову", async ({ page }) => {
    const asked: string[] = [];
    await mockCatalog(page, (url) => {
      asked.push(url.searchParams.get("query") ?? "");
      return found([]);
    });
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await field(page).fill("Інтерстеллар");
    await expect(panel(page).getByText("Збігів у каталозі немає")).toBeVisible();
    await expect(textSearch(page)).toBeVisible();
    await expect(retry(page)).toBeVisible();
    expect(asked).toEqual(["Інтерстеллар"]);
    await retry(page).click();
    await expect.poll(() => asked).toEqual(["Інтерстеллар", "Інтерстеллар"]);
  });
});

test.describe("фільтрів стіни в пошуку нема", () => {
  test("під полем нема фільтрів, навіть коли фокус у полі", async ({ page }) => {
    await openSearch(page);
    await expect(panel(page).getByRole("group", { name: "Фільтри" })).toHaveCount(0);
    for (const name of ["На телевізорі", "Усе додане", "Серіали", "Переглянуте", "Скачуються"]) {
      await expect(panel(page).getByRole("button", { name })).toHaveCount(0);
    }
  });

  test("введення не міняє стіну під пошуком: ні запиту стіни з `q`, ні читання листа очікування", async ({ page }) => {
    const calls = await spyFetch(page);
    await mockCatalogPosters(page);
    await mockCatalog(page, [DUNE]);
    await mockGet(page, "/board/waitlist", { json: { items: [] } });
    const walls = await mockWall(page, [item(1, { id: "dune", title: "Дюна", year: 2021 }), item(2, { id: "matrix", title: "Матриця", year: 1999 })]);
    await page.goto("/");
    await expect(page.getByRole("list", { name: "Тайтли" }).getByRole("link")).toHaveCount(2);
    const before = walls.length;
    await page.keyboard.press("Control+K");
    await field(page).fill("дюна");
    await expect(panel(page).getByRole("option")).toHaveCount(1);
    await page.keyboard.press("Escape");
    await expect(panel(page)).toHaveCount(0);
    await expect(page.getByRole("list", { name: "Тайтли" }).getByRole("link")).toHaveCount(2);
    expect(walls.slice(before)).toEqual([]);
    expect(walls.filter((url) => url.searchParams.has("q") || url.searchParams.has("filter"))).toEqual([]);
    expect((await calls()).filter((call) => call.path === "/board/waitlist")).toEqual([]);
    await expect(page.getByRole("button", { name: "Скинути пошук та фільтри" })).toHaveCount(0);
  });
});

test.describe("фокус на екрані пошуку", () => {
  test("фокус видно: поле, «Закрити», «Шукати за текстом», «Повторити»", async ({ page }) => {
    await openSearch(page, []);
    await field(page).fill("Інтерстеллар");
    await expect(textSearch(page)).toBeVisible();
    const ring = (locator: Locator) => css(locator, ["outline-style", "outline-width"]);
    const wrap = await ring(spot(page));
    expect(wrap["outline-style"]).not.toBe("none");
    expect(px(wrap["outline-width"])).toBeGreaterThanOrEqual(2);
    for (const target of [panel(page).getByRole("button", { name: "Закрити" }), textSearch(page), retry(page)]) {
      await target.focus();
      await page.keyboard.press("Shift+Tab");
      await page.keyboard.press("Tab");
      const look = await ring(target);
      expect(look["outline-style"]).not.toBe("none");
      expect(px(look["outline-width"])).toBeGreaterThanOrEqual(2);
    }
  });
});
