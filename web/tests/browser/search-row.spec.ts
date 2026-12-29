import type { Locator, Page } from "@playwright/test";

import { catalogTitle, mockCatalog, openBoard, searchView } from "./support/search";
import { css, near, px } from "./support/look";
import { bodies, expect, mockGet, mockSend, test } from "./support/test";

// Ряд постерів у пошуку на весь екран за макетом docs/web-board: постер 306×459, радіус 13 px, «Збігів — N / Обери тайтл»,
// клавіші гортання 52×52, позначка на постері, стрілки й Enter. Числа — при 1440×900, допуск ±2 px.

const POSTER = "https://image.tmdb.org/t/p/w500/dune.jpg";
const DUNE = catalogTitle(22, "movie", "Дюна", 2021, { poster: POSTER, in_collection: true });
const OLD = catalogTitle(11, "movie", "Дюна", 1984, { poster: POSTER, in_waitlist: true });
const PROPHECY = catalogTitle(33, "tv", "Дюна: Пророцтво", 2024, { poster: POSTER });
const MANY = Array.from({ length: 10 }, (_, n) => catalogTitle(100 + n, "movie", `Дюна ${String(n + 1)}`, 2000 + n, { poster: POSTER }));

const panel = (page: Page) => page.getByRole("dialog", { name: "Пошук", exact: true });
const field = (page: Page) => panel(page).getByRole("textbox", { name: "Що шукати" });
const option = (page: Page, name: RegExp | string) => panel(page).getByRole("option", { name });
const poster = (locator: Locator) => locator.locator("img");
const row = (page: Page) => panel(page).getByRole("listbox", { name: "Тайтли" });
const next = (page: Page) => panel(page).getByRole("button", { name: "Наступний тайтл" });
const previous = (page: Page) => panel(page).getByRole("button", { name: "Попередній тайтл" });

async function search(page: Page, titles: ReturnType<typeof catalogTitle>[], text = "Дюна"): Promise<void> {
  await page.setViewportSize({ width: 1440, height: 900 });
  await mockCatalog(page, titles);
  await openBoard(page);
  await page.keyboard.press("Control+K");
  await field(page).fill(text);
  await expect(panel(page).getByRole("option")).toHaveCount(titles.length);
}

const bounds = async (locator: Locator) => {
  const found = await locator.boundingBox();
  if (found === null) throw new Error("елемента нема на сторінці");
  return found;
};

test.describe("ряд постерів", () => {
  test("постер 306×459 з радіусом 13 px, під ним назва, рік і тип", async ({ page }) => {
    await search(page, [DUNE, OLD, PROPHECY]);
    const first = poster(option(page, /Дюна.*2021/));
    const found = await bounds(first);
    near(found.width, 306);
    near(found.height, 459);
    expect(px((await css(first, ["border-top-left-radius"]))["border-top-left-radius"])).toBe(13);
    await expect(option(page, /Дюна.*2021/)).toContainText("2021 · Фільм");
    await expect(option(page, /Пророцтво/)).toContainText("2024 · Серіал");
  });

  test("це один ряд: постери на одній лінії, а ряд гортається вбік", async ({ page }) => {
    await search(page, MANY);
    const tops = await Promise.all((await panel(page).getByRole("option").all()).map(async (one) => Math.round((await bounds(poster(one))).y)));
    expect(new Set(tops).size).toBe(1);
    const scroll = await row(page).evaluate((node) => ({ wide: node.scrollWidth > node.clientWidth + 1, overflow: getComputedStyle(node).overflowX }));
    expect(scroll.wide).toBe(true);
    expect(["auto", "scroll"]).toContain(scroll.overflow);
  });

  test("над рядом «Збігів — N / Обери тайтл» і клавіші гортання 52×52", async ({ page }) => {
    await search(page, [DUNE, OLD, PROPHECY]);
    const count = panel(page).getByText(/Збігів — 3/);
    await expect(count).toContainText("Обери тайтл");
    expect((await bounds(count)).y + (await bounds(count)).height).toBeLessThanOrEqual((await bounds(row(page))).y + 1);
    for (const key of [previous(page), next(page)]) {
      const found = await bounds(key);
      near(found.width, 52);
      near(found.height, 52);
    }
  });

  test("збіг один — клавіш гортання нема", async ({ page }) => {
    await search(page, [DUNE]);
    await expect(panel(page).getByText(/Збігів — 1/)).toBeVisible();
    await expect(next(page)).toHaveCount(0);
    await expect(previous(page)).toHaveCount(0);
  });

  test("«У колекції» й «В очікуванні» — позначка на самому постері вгорі ліворуч", async ({ page }) => {
    await search(page, [DUNE, OLD, PROPHECY]);
    for (const [name, text] of [[/Дюна.*2021/, "У колекції"], [/Дюна.*1984/, "В очікуванні"]] as const) {
      const art = await bounds(poster(option(page, name)));
      const mark = await bounds(option(page, name).getByText(text, { exact: true }));
      expect(mark.x).toBeGreaterThanOrEqual(art.x);
      expect(mark.y).toBeGreaterThanOrEqual(art.y);
      expect(mark.x + mark.width).toBeLessThanOrEqual(art.x + art.width / 2);
      expect(mark.y + mark.height).toBeLessThanOrEqual(art.y + art.height / 4);
    }
    await expect(option(page, /Пророцтво/).getByText(/У колекції|В очікуванні/)).toHaveCount(0);
  });

  test("клавіші гортання зсувають ряд, а на краю вимкнені", async ({ page }) => {
    await search(page, MANY);
    await expect(previous(page)).toBeDisabled();
    const was = await row(page).evaluate((node) => node.scrollLeft);
    await next(page).click();
    await expect.poll(() => row(page).evaluate((node) => node.scrollLeft)).toBeGreaterThan(was);
    await expect(previous(page)).toBeEnabled();
  });
});

test.describe("клавіатура", () => {
  test("стрілки ведуть по ряду: праворуч і ліворуч, а вниз і вгору — так само", async ({ page }) => {
    await search(page, [DUNE, OLD, PROPHECY]);
    await expect(option(page, /Дюна.*2021/)).toHaveAttribute("aria-selected", "true");
    await field(page).press("End");
    await page.keyboard.press("ArrowRight");
    await expect(option(page, /Дюна.*1984/)).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("ArrowDown");
    await expect(option(page, /Пророцтво/)).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("ArrowLeft");
    await expect(option(page, /Дюна.*1984/)).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("ArrowUp");
    await expect(option(page, /Дюна.*2021/)).toHaveAttribute("aria-selected", "true");
  });

  test("вибраний постер завжди видно: ряд іде за стрілками й назад", async ({ page }) => {
    await search(page, MANY);
    const visible = async (name: RegExp) => {
      const inside = await option(page, name).evaluate((node) => {
        const one = node.getBoundingClientRect();
        const list = (node.parentElement as HTMLElement).getBoundingClientRect();
        return one.left >= list.left - 1 && one.right <= list.right + 1;
      });
      expect(inside, String(name)).toBe(true);
    };
    await field(page).press("End");
    for (let n = 2; n <= 10; n++) {
      await page.keyboard.press("ArrowRight");
      await expect(option(page, new RegExp(`^Дюна ${String(n)} `))).toHaveAttribute("aria-selected", "true");
      await visible(new RegExp(`^Дюна ${String(n)} `));
    }
    for (let n = 9; n >= 1; n--) {
      await page.keyboard.press("ArrowLeft");
      await expect(option(page, new RegExp(`^Дюна ${String(n)} `))).toHaveAttribute("aria-selected", "true");
      await visible(new RegExp(`^Дюна ${String(n)} `));
    }
  });

  test("Enter відкриває роздачі вибраного тайтла", async ({ page }) => {
    await mockGet(page, "/board/searches/abc", { json: searchView() });
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await search(page, [DUNE, OLD, PROPHECY]);
    await field(page).press("End");
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Дюна", tmdb_id: 11, kind: "movie" }]);
  });
});
