import type { Locator, Page } from "@playwright/test";

import { expect, mockGet, test } from "./support/test";
import { nextSeason, prevSeason, season, seasonKeys, seasonToggle, tvCard } from "./support/series";
import { cardOf, openTitle } from "./support/title";

type Box = { x: number; y: number; width: number; height: number };
const box = async (target: Locator): Promise<Box> => {
  const found = await target.boundingBox();
  if (found === null) throw new Error("елемента не видно");
  return found;
};
const near = (actual: number, wanted: number, tolerance = 2) => {
  expect(Math.abs(actual - wanted)).toBeLessThanOrEqual(tolerance);
};
const css = (target: Locator, property: string) => target.evaluate((node, name) => getComputedStyle(node).getPropertyValue(name), property);

const tabs = (page: Page) => page.getByRole("tablist", { name: "Дані тайтла" });
const watching = (patch = {}) => tvCard([season(1, { watching: true, have: 4, total: 8, ...patch }), season(2, { watching: true, have: 4, total: 8, ...patch })]);

test.describe("картка серіалу: сезони й стеження", () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockGet(page, "/board/account", { json: { next_checks: { series: "2026-12-29T10:00:00Z" } } });
    await openTitle(page, watching());
  });

  test("сезони → рядок «‹ Сезон 2 ›»: стрілки 52×52 по боках клавіші з номером", async ({ page }) => {
    await expect(seasonToggle(page)).toHaveText("Сезон 2");
    const prev = await box(prevSeason(page));
    const toggle = await box(seasonToggle(page));
    const next = await box(nextSeason(page));
    near(prev.width, 52);
    near(prev.height, 52);
    near(next.width, 52);
    near(next.height, 52);
    expect(toggle.x).toBeGreaterThanOrEqual(prev.x + prev.width - 1);
    expect(next.x).toBeGreaterThanOrEqual(toggle.x + toggle.width - 1);
    near(prev.y, toggle.y, 2);
    near(next.y, toggle.y, 2);
    await expect(seasonToggle(page)).toHaveText("Сезон 2");
    await expect(seasonKeys(page)).toBeVisible();
  });

  test("стеження → «Стежимо», час перевірки й клавіша-дзвін праворуч", async ({ page }) => {
    const text = page.getByText("Стежимо", { exact: true });
    const next = page.getByText(/^Наступна перевірка /);
    const bell = page.getByRole("button", { name: "Припинити стеження" });
    await expect(text).toBeVisible();
    await expect(next).toBeVisible();
    const rect = await box(bell);
    near(rect.width, 52);
    near(rect.height, 52);
    expect(rect.x).toBeGreaterThanOrEqual((await box(text)).x + (await box(text)).width);
    expect(rect.x).toBeGreaterThanOrEqual((await box(next)).x + (await box(next)).width - 1);
    near(rect.y + rect.height / 2, (await box(text)).y + (await box(text)).height / 2, 30);
  });
});

test.describe("картка: вкладки", () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openTitle(page, cardOf());
  });

  test("вкладки → клавіші 52 px заввишки; «Очікування» → у тому самому рядку праворуч", async ({ page }) => {
    const list = await box(tabs(page));
    let last = 0;
    for (const name of ["Нотатка", "Файл", "Історія"]) {
      const rect = await box(page.getByRole("tab", { name }));
      near(rect.height, 52);
      near(rect.y, list.y, 2);
      last = Math.max(last, rect.x + rect.width);
    }
    const wait = await box(page.getByRole("link", { name: "Очікування", exact: true }));
    near(wait.y, list.y, 2);
    near(wait.height, 52);
    expect(wait.x).toBeGreaterThanOrEqual(last);
    const panel = await box(page.locator(".title-card .title-tabs"));
    expect(wait.x + wait.width).toBeGreaterThan(panel.x + panel.width - 60);
  });

  test("«Файл» → дві колонки: підпис 13 px над значенням 16 px", async ({ page }) => {
    await page.getByRole("tab", { name: "Файл" }).click();
    const terms = page.getByRole("tabpanel").locator("dt");
    const first = terms.nth(0);
    const second = terms.nth(1);
    expect(await css(first, "font-size")).toBe("13px");
    expect(await css(page.getByRole("tabpanel").locator("dd").first(), "font-size")).toBe("16px");
    const label = await box(first);
    const value = await box(page.getByRole("tabpanel").locator("dd").first());
    expect(value.y).toBeGreaterThanOrEqual(label.y + label.height - 1);
    near(value.x, label.x, 2);
    expect((await box(second)).x).toBeGreaterThan(label.x + 100);
  });
});

test.describe("картка: портретна орієнтація", () => {
  test("834×1194 → вкладки на всю ширину під постером", async ({ page }) => {
    await page.setViewportSize({ width: 834, height: 1194 });
    await openTitle(page, cardOf());
    const poster = await box(page.locator(".title-card .title-poster"));
    const panel = await box(page.locator(".title-card .title-tabs"));
    const top = await box(page.locator(".title-card .title-main"));
    expect(panel.y).toBeGreaterThanOrEqual(poster.y + poster.height - 1);
    near(panel.width, 834 - 10);
    expect(await css(page.locator(".title-card .title-tabs"), "background-color")).toBe("rgb(36, 36, 40)");
    expect(top.x).toBeGreaterThanOrEqual(poster.x + poster.width - 1);
  });
});
