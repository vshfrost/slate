import type { Page } from "@playwright/test";

import type { TitleCard } from "../../src/title/types";
import { card, menuLink, mockWaitlist, toWaitlist } from "./support/return";
import { openGrid, pickSeason, season, seasonCell, seasonToggle, tvCard } from "./support/series";
import { expect, mockGet, test } from "./support/test";
import { openTitle } from "./support/title";

// Повернення в картку: вибраний сезон, вкладка й прокрутка ті самі.

const story = "Дуже довгий опис тайтла, щоб верхня панель картки прокручувалась. ".repeat(12);
const series = (numbers: number[]): TitleCard => tvCard(numbers.map((n) => season(n, { have: 10 })), { overview: story });

const tab = (page: Page, name: string) => card(page).getByRole("tab", { name, exact: true });
const details = (page: Page) => card(page).locator("details");

// Прокрутка частин картки, що гортаються окремо: вся картка, верхня панель і панель вкладок.
const scrolls = (page: Page) =>
  page.evaluate(() => [".title-card", ".title-main", ".title-tabs"].map((part) => document.querySelector(part)?.scrollTop ?? -1));

async function scrollParts(page: Page, tops: Record<string, number>): Promise<number[]> {
  await page.evaluate((to) => {
    for (const [part, top] of Object.entries(to)) {
      const node = document.querySelector(part);
      if (node !== null) node.scrollTop = top;
    }
  }, tops);
  return scrolls(page);
}

// Картка серіалу з вибраним першим сезоном (типовий — другий), вкладкою «Файл» і розкритим «Докладніше».
async function chooseOnCard(page: Page, current: () => TitleCard = () => series([1, 2])): Promise<void> {
  await mockWaitlist(page);
  await openTitle(page, series([1, 2]), current);
  await pickSeason(page, 1);
  await tab(page, "Файл").click();
  await details(page).locator("summary").click();
  await expect(details(page)).toHaveAttribute("open");
}

async function expectChosen(page: Page): Promise<void> {
  await expect(seasonToggle(page)).toHaveText("Сезон 1");
  await expect(tab(page, "Файл")).toHaveAttribute("aria-selected", "true");
  await expect(details(page)).toHaveAttribute("open");
}

test.describe("горизонтально: гортаються панелі", () => {
  test.use({ viewport: { width: 1024, height: 600 } });

  test("сезон, вкладка й прокрутка → «Лист очікування» → назад: усе на місці", async ({ page }) => {
    await chooseOnCard(page);
    const before = await scrollParts(page, { ".title-main": 60, ".title-tabs": 300 });
    expect(before).toEqual([0, 60, 300]);
    await toWaitlist(page);
    await page.goBack();
    await expectChosen(page);
    await expect.poll(() => scrolls(page)).toEqual(before);
  });
});

test.describe("вертикально: гортається вся картка", () => {
  test.use({ viewport: { width: 834, height: 1194 } });

  test("сезон, вкладка й прокрутка → «Лист очікування» → назад: усе на місці", async ({ page }) => {
    await chooseOnCard(page);
    const before = await scrollParts(page, { ".title-card": 400 });
    expect(before).toEqual([400, 0, 0]);
    await toWaitlist(page);
    await page.goBack();
    await expectChosen(page);
    await expect.poll(() => scrolls(page)).toEqual(before);
  });
});

test("поки людини не було, вибраний сезон зник → наявний сезон на тій самій вкладці, помилки нема", async ({ page }) => {
  let current = series([1, 2]);
  await chooseOnCard(page, () => current);
  await menuLink(page, "Автопошук").click();
  await expect(page.getByRole("heading", { level: 1, name: "Лист очікування" })).toBeVisible();
  current = series([2]);
  await page.goBack();
  await expect(seasonToggle(page)).toHaveText("Сезон 2");
  await openGrid(page);
  await expect(seasonCell(page, 1)).toHaveCount(0);
  await expect(tab(page, "Файл")).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("поки людини не було, тайтл зник → «Тайтла вже нема», помилки нема", async ({ page }) => {
  let gone = false;
  await mockWaitlist(page);
  await openTitle(page, series([1]));
  await mockGet(page, "/board/titles/t1", () => (gone ? { status: 404, json: { code: "not_found" } } : { json: series([1]) }));
  await toWaitlist(page);
  gone = true;
  await page.goBack();
  await expect(card(page).getByRole("status")).toHaveText("Тайтла вже нема. Його могли прибрати.");
  await expect(page.getByRole("alert")).toHaveCount(0);
});
