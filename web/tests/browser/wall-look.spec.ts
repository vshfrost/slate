import type { Locator, Page } from "@playwright/test";

import { expect, test } from "./support/test";
import { item, items, mockWall, wallLinks } from "./support/wall";

// Вигляд стіни з макета (docs/web-board) — так, як його рахує браузер.

async function box(locator: Locator): Promise<{ x: number; y: number; width: number; height: number }> {
  const found = await locator.boundingBox();
  if (found === null) throw new Error("Елемента нема на екрані");
  return found;
}

for (const [width, columns] of [
  [1024, 6],
  [1100, 6],
  [1101, 8],
] as const) {
  test(`вікно ${String(width)} px → ${String(columns)} колонок без проміжків`, async ({ page }) => {
    await page.setViewportSize({ width, height: 720 });
    await mockWall(page, items(16));
    await page.goto("/");
    const cards = wallLinks(page);
    await expect(cards).toHaveCount(16);
    const first = await box(cards.nth(0));
    const second = await box(cards.nth(1));
    const lastInRow = await box(cards.nth(columns - 1));
    const below = await box(cards.nth(columns));
    expect(lastInRow.y).toBeCloseTo(first.y, 0);
    expect(second.x - (first.x + first.width)).toBeCloseTo(0, 0);
    expect(below.x).toBeCloseTo(first.x, 0);
    expect(below.y - (first.y + first.height)).toBeCloseTo(0, 0);
  });
}

// Два значки: видно і відступ від краю, і проміжок між ними.
async function openCardWithBadges(page: Page): Promise<Locator> {
  await mockWall(page, [item(1, { title: "Дюна", available: true, watched: true })]);
  await page.goto("/");
  const card = wallLinks(page);
  await expect(card).toBeVisible();
  // Вказівник Chromium від початку в куті (0, 0), тобто на першій картці: відводимо його на порожній низ меню.
  const menu = await box(page.getByRole("navigation", { name: "Меню" }));
  await page.mouse.move(menu.x + menu.width / 2, menu.y + menu.height - 1);
  return card;
}

// Вигляд спокою. Тести наведення й фокуса теж починають із нього, інакше зміна нічого не доводить.
async function expectResting(card: Locator): Promise<void> {
  const poster = card.locator(".wall-poster");
  await expect(poster).toHaveCSS("filter", "grayscale(1)");
  await expect(poster).toHaveCSS("transform", "none");
  await expect(card.locator(".wall-title")).toHaveCSS("opacity", "0");
  await expect(card.locator(".wall-badges")).toHaveCSS("opacity", "1");
}

test("у спокої: постер 2:3 на всю картку без заокруглень, холодний дуотон, назву не видно", async ({ page }) => {
  const card = await openCardWithBadges(page);
  await expectResting(card);
  const poster = card.locator(".wall-poster");
  await expect(poster).toHaveCSS("object-fit", "cover");
  await expect(poster).toHaveCSS("border-radius", "0px");
  await expect(card).toHaveCSS("border-radius", "0px");
  const size = await box(card);
  expect(size.height / size.width).toBeCloseTo(1.5, 1);
  const picture = await box(poster);
  for (const side of ["x", "y", "width", "height"] as const) expect(picture[side]).toBeCloseTo(size[side], 0);
});

test("значки внизу ліворуч: відступ 9 px, проміжок 4 px", async ({ page }) => {
  const card = await openCardWithBadges(page);
  const badges = card.getByRole("img");
  await expect(badges).toHaveCount(2);
  const frame = await box(card);
  const first = await box(badges.nth(0));
  const second = await box(badges.nth(1));
  expect(first.x - frame.x).toBeCloseTo(9, 0);
  expect(frame.y + frame.height - (first.y + first.height)).toBeCloseTo(9, 0);
  expect(second.x - (first.x + first.width)).toBeCloseTo(4, 0);
  await expect(card.locator(".wall-badges")).toHaveCSS("opacity", "1");
});

const STATES: [string, (page: Page, card: Locator) => Promise<void>][] = [
  ["наведення", (_page, card) => card.hover()],
  [
    "фокус із клавіатури",
    async (page, card) => {
      // Tab з останнього пункту меню переходить на першу картку стіни.
      await page.getByRole("link", { name: "Кабінет" }).focus();
      await page.keyboard.press("Tab");
      await expect(card).toBeFocused();
    },
  ],
];
for (const [state, enter] of STATES) {
  test(`${state}: колір, збільшення 1,075, назву видно, значки зникли з очей, але не з тексту`, async ({ page }) => {
    const card = await openCardWithBadges(page);
    await expectResting(card);
    await enter(page, card);
    const poster = card.locator(".wall-poster");
    await expect(poster).toHaveCSS("filter", "none");
    await expect(poster).toHaveCSS("transform", "matrix(1.075, 0, 0, 1.075, 0, 0)");
    await expect(card.locator(".wall-title")).toHaveCSS("opacity", "1");
    await expect(card.locator(".wall-badges")).toHaveCSS("opacity", "0");
    await expect(card).toHaveAccessibleName(/Доступно/);
  });
}

test("фокус на картці видно контуром усередині неї", async ({ page }) => {
  const card = await openCardWithBadges(page);
  await expect(card).toHaveCSS("outline-style", "none");
  await page.getByRole("link", { name: "Кабінет" }).focus();
  await page.keyboard.press("Tab");
  await expect(card).toBeFocused();
  await expect(card).toHaveCSS("outline-style", "solid");
  await expect(card).toHaveCSS("outline-width", "2px");
  await expect(card).toHaveCSS("outline-offset", "-2px");
});
