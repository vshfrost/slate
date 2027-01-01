import type { Page } from "@playwright/test";

import { manySeasons, openGrid, season, seasonCell, seasonKeys, seasonToggle, tvCard } from "./support/series";
import { expect, test } from "./support/test";
import { openTitle } from "./support/title";

const field = (page: Page) => seasonKeys(page).getByRole("textbox", { name: /^Номер сезону/ });
const ranges = (page: Page) => seasonKeys(page).getByRole("group", { name: "Діапазони сезонів", exact: true }).getByRole("button");
const typeSeason = async (page: Page, text: string) => {
  await field(page).fill(text);
  await field(page).press("Enter");
};

test.describe("сезони в картці: поле «№ сезону»", () => {
  test("10 сезонів → поля нема", async ({ page }) => {
    await openTitle(page, manySeasons(10));
    await openGrid(page);
    await expect(field(page)).toHaveCount(0);
  });

  test("11 сезонів → поле «№ сезону» з назвою «Номер сезону від 1 до 11»", async ({ page }) => {
    await openTitle(page, manySeasons(11));
    await openGrid(page);
    await expect(field(page)).toBeVisible();
    await expect(field(page)).toHaveAttribute("placeholder", "№ сезону");
    await expect(field(page)).toHaveAccessibleName("Номер сезону від 1 до 11");
  });

  test("поле відкрито лише в розгорнутій сітці", async ({ page }) => {
    await openTitle(page, manySeasons(37));
    await expect(seasonToggle(page)).toHaveAttribute("aria-expanded", "false");
    await expect(field(page)).toHaveCount(0);
  });

  test("«7» і Enter → сезон 7, сітку згорнуто", async ({ page }) => {
    await openTitle(page, manySeasons(37));
    await openGrid(page);
    await typeSeason(page, "7");
    await expect(seasonToggle(page)).toHaveText("Сезон 7");
    await expect(seasonToggle(page)).toHaveAttribute("aria-expanded", "false");
  });

  test("кнопка «Перейти до сезону» робить те саме, що Enter", async ({ page }) => {
    await openTitle(page, manySeasons(37));
    await openGrid(page);
    await field(page).fill("12");
    await seasonKeys(page).getByRole("button", { name: "Перейти до сезону", exact: true }).click();
    await expect(seasonToggle(page)).toHaveText("Сезон 12");
  });

  for (const text of ["0", "1.5", "abc", "146", "-3", "1e2"]) {
    test(`«${text}» з 145 сезонів → пояснення з діапазоном, сезон не змінюється, сітка лишається`, async ({ page }) => {
      await openTitle(page, manySeasons(145));
      await openGrid(page);
      await typeSeason(page, text);
      await expect(seasonKeys(page).getByRole("alert")).toHaveText("Введи номер сезону від 1 до 145");
      await expect(seasonToggle(page)).toHaveText("Сезон 145");
      await expect(seasonToggle(page)).toHaveAttribute("aria-expanded", "true");
    });
  }

  test("порожнє поле → те саме пояснення", async ({ page }) => {
    await openTitle(page, manySeasons(37));
    await openGrid(page);
    await field(page).press("Enter");
    await expect(seasonKeys(page).getByRole("alert")).toHaveText("Введи номер сезону від 1 до 37");
    await expect(seasonToggle(page)).toHaveText("Сезон 37");
  });

  test("номер у межах, але сезону нема в колекції → «Сезону 5 немає в колекції»", async ({ page }) => {
    await openTitle(page, tvCard([1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12].map((n) => season(n))));
    await openGrid(page);
    await typeSeason(page, "5");
    await expect(seasonKeys(page).getByRole("alert")).toHaveText("Сезону 5 немає в колекції");
    await expect(seasonToggle(page)).toHaveText("Сезон 12");
  });

  test("пояснення зникає, коли продовжують вводити", async ({ page }) => {
    await openTitle(page, manySeasons(37));
    await openGrid(page);
    await typeSeason(page, "99");
    await expect(seasonKeys(page).getByRole("alert")).toHaveText("Введи номер сезону від 1 до 37");
    await field(page).fill("3");
    await expect(seasonKeys(page).getByRole("alert")).toHaveText("");
  });
});

test.describe("сезони в картці: діапазони по 40", () => {
  test("40 сезонів → діапазонів нема, усі сорок у сітці", async ({ page }) => {
    await openTitle(page, manySeasons(40));
    await openGrid(page);
    await expect(ranges(page)).toHaveCount(0);
    await expect(seasonKeys(page).locator("[data-season]")).toHaveCount(40);
  });

  test("145 сезонів → 1–40, 41–80, 81–120, 121–145; відкрито діапазон вибраного сезону", async ({ page }) => {
    await openTitle(page, manySeasons(145));
    await openGrid(page);
    await expect(ranges(page)).toHaveText(["1–40", "41–80", "81–120", "121–145"]);
    await expect(ranges(page).nth(3)).toHaveAttribute("aria-pressed", "true");
    await expect(seasonKeys(page).locator("[data-season]")).toHaveCount(25);
    await expect(seasonCell(page, 121)).toBeVisible();
    await expect(seasonCell(page, 120)).toHaveCount(0);
  });

  test("перемикання діапазону сезону не вибирає: сітка лишається відкритою, вибір той самий", async ({ page }) => {
    await openTitle(page, manySeasons(145));
    await openGrid(page);
    await ranges(page).nth(1).click();
    await expect(ranges(page).nth(1)).toHaveAttribute("aria-pressed", "true");
    await expect(ranges(page).nth(3)).toHaveAttribute("aria-pressed", "false");
    await expect(seasonKeys(page).locator("[data-season]")).toHaveCount(40);
    await expect(seasonCell(page, 41)).toBeVisible();
    await expect(seasonCell(page, 80)).toBeVisible();
    await expect(seasonToggle(page)).toHaveText("Сезон 145");
    await expect(seasonToggle(page)).toHaveAttribute("aria-expanded", "true");
  });

  test("сезон з іншого діапазону вибирається клітинкою", async ({ page }) => {
    await openTitle(page, manySeasons(145));
    await openGrid(page);
    await ranges(page).nth(1).click();
    await seasonCell(page, 67).click();
    await expect(seasonToggle(page)).toHaveText("Сезон 67");
    await expect(seasonToggle(page)).toHaveAttribute("aria-expanded", "false");
  });

  test("номер 67 у полі → сезон 67; сітка відкривається на діапазоні 41–80", async ({ page }) => {
    await openTitle(page, manySeasons(145));
    await openGrid(page);
    await typeSeason(page, "67");
    await expect(seasonToggle(page)).toHaveText("Сезон 67");
    await openGrid(page);
    await expect(ranges(page).nth(1)).toHaveAttribute("aria-pressed", "true");
    await expect(seasonCell(page, 67)).toHaveAttribute("aria-pressed", "true");
  });

  test("діапазон, який роздивлявся, після згортання й нового розгортання знову за вибраним сезоном", async ({ page }) => {
    await openTitle(page, manySeasons(145));
    await openGrid(page);
    await ranges(page).nth(0).click();
    await seasonToggle(page).click();
    await seasonToggle(page).click();
    await expect(ranges(page).nth(3)).toHaveAttribute("aria-pressed", "true");
  });
});
