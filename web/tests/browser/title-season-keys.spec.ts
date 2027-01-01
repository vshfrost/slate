import type { Page } from "@playwright/test";

import { manySeasons, openGrid, seasonCell, seasonKeys, seasonToggle, tvCard, season } from "./support/series";
import { expect, test } from "./support/test";
import { openTitle } from "./support/title";
import { mockWall } from "./support/wall";

const card = (page: Page) => page.getByRole("region", { name: "Картка тайтла", exact: true });
const columns = (page: Page) =>
  seasonCell(page, 1).evaluate((node) => getComputedStyle(node.parentElement as HTMLElement).gridTemplateColumns.split(" ").length);

// Розгортає сітку з клавіатури: фокус на рядку, Enter.
async function openByKeyboard(page: Page): Promise<void> {
  await expect(seasonToggle(page)).toBeVisible();
  await seasonToggle(page).focus();
  await page.keyboard.press("Enter");
  await expect(seasonToggle(page)).toHaveAttribute("aria-expanded", "true");
}

test.describe("сезони в картці: клавіатура", () => {
  test("розгорнули Enter → фокус на вибраному сезоні", async ({ page }) => {
    await openTitle(page, manySeasons(20));
    await openByKeyboard(page);
    await expect(seasonCell(page, 20)).toBeFocused();
  });

  test("у сітці один стоп Tab — клітинка з фокусом", async ({ page }) => {
    await openTitle(page, manySeasons(20));
    await openByKeyboard(page);
    await expect(seasonKeys(page).locator('[data-season][tabindex="0"]')).toHaveCount(1);
    await expect(seasonKeys(page).locator('[data-season][tabindex="-1"]')).toHaveCount(19);
  });

  test("← і → переносять фокус на сусідній сезон, вибір не змінюється", async ({ page }) => {
    await openTitle(page, manySeasons(20));
    await openByKeyboard(page);
    await page.keyboard.press("ArrowLeft");
    await expect(seasonCell(page, 19)).toBeFocused();
    await page.keyboard.press("ArrowLeft");
    await page.keyboard.press("ArrowRight");
    await expect(seasonCell(page, 19)).toBeFocused();
    await expect(seasonToggle(page)).toHaveText("Сезон 20");
  });

  test("↑ і ↓ переносять фокус на рядок вище й нижче", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openTitle(page, manySeasons(30));
    await openByKeyboard(page);
    const width = await columns(page);
    expect(width).toBeGreaterThan(1);
    await page.keyboard.press("ArrowUp");
    await expect(seasonCell(page, 30 - width)).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(seasonCell(page, 30)).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(seasonCell(page, 30)).toBeFocused();
  });

  test("стрілки не виходять за 1 і за останній сезон", async ({ page }) => {
    await openTitle(page, manySeasons(5));
    await openByKeyboard(page);
    await page.keyboard.press("ArrowRight");
    await expect(seasonCell(page, 5)).toBeFocused();
    await page.keyboard.press("Home");
    await page.keyboard.press("ArrowLeft");
    await expect(seasonCell(page, 1)).toBeFocused();
  });

  test("Home → перший сезон, End → останній; вибір не змінюється", async ({ page }) => {
    await openTitle(page, manySeasons(145, { last_played: { at: "2026-03-02T12:00:00Z", season: 67, episode: 1 } }));
    await openByKeyboard(page);
    await page.keyboard.press("Home");
    await expect(seasonCell(page, 1)).toBeFocused();
    await page.keyboard.press("End");
    await expect(seasonCell(page, 145)).toBeFocused();
    await expect(seasonToggle(page)).toHaveText("Сезон 67");
  });

  test("→ з 40 → сезон 41: діапазон перемикається, фокус на 41, сезон не вибрано", async ({ page }) => {
    await openTitle(page, manySeasons(145, { last_played: { at: "2026-03-02T12:00:00Z", season: 40, episode: 1 } }));
    await openByKeyboard(page);
    await page.keyboard.press("ArrowRight");
    await expect(seasonCell(page, 41)).toBeFocused();
    await expect(seasonToggle(page)).toHaveText("Сезон 40");
    await expect(seasonKeys(page).getByRole("button", { name: "41–80", exact: true })).toHaveAttribute("aria-pressed", "true");
  });

  test("Enter на сезоні → вибрано, сітку згорнуто, фокус на рядку", async ({ page }) => {
    await openTitle(page, manySeasons(20));
    await openByKeyboard(page);
    await page.keyboard.press("ArrowLeft");
    await page.keyboard.press("Enter");
    await expect(seasonToggle(page)).toHaveText("Сезон 19");
    await expect(seasonToggle(page)).toHaveAttribute("aria-expanded", "false");
    await expect(seasonToggle(page)).toBeFocused();
  });

  test("фокус клітинки видно", async ({ page }) => {
    await openTitle(page, manySeasons(5));
    await openByKeyboard(page);
    const outline = await seasonCell(page, 5).evaluate((node) => getComputedStyle(node).outlineStyle !== "none" && getComputedStyle(node).outlineWidth !== "0px");
    expect(outline).toBe(true);
  });

  test("Esc з розгорнутою сіткою → сітку згорнуто, картка відкрита, фокус на рядку", async ({ page }) => {
    await openTitle(page, manySeasons(20));
    await openByKeyboard(page);
    await page.keyboard.press("Escape");
    await expect(seasonToggle(page)).toHaveAttribute("aria-expanded", "false");
    await expect(seasonToggle(page)).toBeFocused();
    await expect(card(page)).toBeVisible();
    expect(new URL(page.url()).pathname).toBe("/title/t1");
  });

  test("Esc ще раз, сітка згорнута → картку закрито", async ({ page }) => {
    await mockWall(page, []);
    await openTitle(page, manySeasons(20));
    await openByKeyboard(page);
    await page.keyboard.press("Escape");
    await expect(card(page)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(card(page)).toHaveCount(0);
  });

  test("Esc у полі «№ сезону» теж лише згортає сітку", async ({ page }) => {
    await openTitle(page, manySeasons(20));
    await openGrid(page);
    await seasonKeys(page).getByRole("textbox").focus();
    await page.keyboard.press("Escape");
    await expect(seasonToggle(page)).toHaveAttribute("aria-expanded", "false");
    await expect(card(page)).toBeVisible();
  });
});

test.describe("сезони в картці: замість чинних кнопок", () => {
  test("чотирнадцять сезонів → згорнутий рядок має три кнопки: «‹», «Сезон N», «›»", async ({ page }) => {
    await openTitle(page, manySeasons(14));
    await expect(seasonKeys(page).getByRole("button")).toHaveCount(3);
    await expect(seasonKeys(page).getByRole("button", { name: "01", exact: true })).toHaveCount(0);
  });

  test("вибір сезону міняє роздачу, як раніше", async ({ page }) => {
    await openTitle(page, tvCard([season(1, {}, { tracker: "Перший" }), season(2, {}, { tracker: "Другий" })]));
    await page.getByRole("tab", { name: "Файл" }).click();
    await expect(page.getByText("Другий ·")).toBeVisible();
    await openGrid(page);
    await seasonCell(page, 1).click();
    await expect(page.getByText("Перший ·")).toBeVisible();
  });
});
