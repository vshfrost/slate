import type { Locator, Page } from "@playwright/test";

import { expect, test } from "./support/test";
import { builder, entry, openBuilder } from "./support/waitlist";

// Умови тайтла як у макеті, захист: це виконувалось і до змін, нова розкладка має це зберегти
// (вибір клавішами, дії поруч, підтвердження на місці клавіш, розмір цілей, фокус).

test.use({ viewport: { width: 1440, height: 900 } });

const box = async (node: Locator) => {
  await expect(node).toBeVisible();
  const found = await node.boundingBox();
  if (found === null) throw new Error("елемента не видно");
  return found;
};
const within = (value: number, expected: number, tolerance = 2): void => {
  expect(Math.abs(value - expected), `${String(value)} ≠ ${String(expected)}`).toBeLessThanOrEqual(tolerance);
};

const category = (page: Page, name: string) => builder(page).getByRole("group", { name, exact: true });
const check = (page: Page) => builder(page).getByRole("button", { name: "Перевірити зараз", exact: true });
const stop = (page: Page) => builder(page).getByRole("button", { name: "Припинити стеження", exact: true });
const cancel = (page: Page) => builder(page).getByRole("button", { name: "Скасувати", exact: true });
const first = (page: Page) => category(page, "Роздільність");
const settled = (page: Page) => page.evaluate(() => Promise.all(document.getAnimations().filter((one) => one.effect?.getComputedTiming().iterations !== Infinity).map((one) => one.finished)));

test.describe("захист", () => {
  test("прапорців нема: варіанти — клавіші з aria-pressed", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await expect(builder(page).getByRole("checkbox")).toHaveCount(0);
    await expect(category(page, "Роздільність").getByRole("button", { name: "1080p", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(category(page, "Роздільність").getByRole("button", { name: "720p", exact: true })).toHaveAttribute("aria-pressed", "false");
  });

  test("вибрані виділено фіолетовим склом, решта — ні", async ({ page }) => {
    await openBuilder(page, [entry()]);
    const on = category(page, "Роздільність").getByRole("button", { name: "1080p", exact: true });
    const off = category(page, "Роздільність").getByRole("button", { name: "720p", exact: true });
    await expect(on).toHaveCSS("background-color", "rgba(88, 32, 185, 0.65)");
    await expect(off).not.toHaveCSS("background-color", "rgba(88, 32, 185, 0.65)");
    await off.click();
    await expect(off).toHaveCSS("background-color", "rgba(88, 32, 185, 0.65)");
  });

  test("кнопки не менші за 44×44", async ({ page }) => {
    await page.setViewportSize({ width: 1194, height: 834 });
    await openBuilder(page, [entry({ kind: "tv", season: 2 })]);
    await expect.poll(() => builder(page).locator("button").evaluateAll((nodes) =>
      nodes.map((node) => ({ name: node.getAttribute("aria-label") ?? node.textContent, box: node.getBoundingClientRect() }))
        .filter(({ box: found }) => found.width > 0 && (found.width < 43.9 || found.height < 43.9))
        .map(({ name }) => name))).toEqual([]);
  });

  test("фокус на клавіші видно: контур 2 px", async ({ page }) => {
    await openBuilder(page, [entry()]);
    const key = category(page, "Роздільність").getByRole("button", { name: "720p", exact: true });
    await key.focus();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Tab");
    const outline = await key.evaluate((node) => `${getComputedStyle(node).outlineStyle} ${getComputedStyle(node).outlineWidth}`);
    expect(outline).toBe("solid 2px");
  });

  test("«Перевірити зараз» і «Припинити стеження» — поруч, в одному рядку", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await settled(page);
    const left = await box(check(page));
    const right = await box(stop(page));
    within(left.y, right.y);
    within(left.height, right.height);
    expect(right.x).toBeGreaterThan(left.x + left.width);
    expect(right.x - (left.x + left.width)).toBeLessThan(40);
  });

  test("помилка запису — причина над діями", async ({ page }) => {
    await openBuilder(page, [entry({ stage: "error", auto: { method: "stream", quality: "1080p", others: 0, error: "Бракує 8 ГБ" } })]);
    await settled(page);
    const reason = await box(builder(page).getByRole("alert").filter({ hasText: "Бракує 8 ГБ" }));
    expect((await box(stop(page))).y).toBeGreaterThan(reason.y + reason.height);
  });

  test("стає на місце клавіш: «Скасувати» — де була «Перевірити зараз», умови не зсуваються", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await settled(page);
    const checkBefore = await box(check(page));
    const stopBefore = await box(stop(page));
    const conditionsBefore = await box(first(page));
    await stop(page).click();
    await expect(builder(page).getByText("Припинити стеження за «Початок»? Додана роздача лишиться.")).toBeVisible();
    // Клавіша під курсором піднімається на 1 px за 200 мс: відводимо курсор і чекаємо кінця переходу.
    await page.mouse.move(0, 0);
    await settled(page);
    expect(await box(cancel(page))).toEqual(checkBefore);
    expect(await box(stop(page))).toEqual(stopBefore);
    expect(await box(first(page))).toEqual(conditionsBefore);
  });

  test("«Спершу збережемо зміни умов» з'являється без зсуву клавіш і умов", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await settled(page);
    const checkBefore = await box(check(page));
    const conditionsBefore = await box(first(page));
    await builder(page).getByRole("group", { name: "Діапазон", exact: true }).getByRole("button", { name: "SDR", exact: true }).click();
    await expect(builder(page).getByText("Спершу збережемо зміни умов.")).toBeVisible();
    expect(await box(check(page))).toEqual(checkBefore);
    expect(await box(first(page))).toEqual(conditionsBefore);
  });
});

test.describe("1194×834", () => {
  test.use({ viewport: { width: 1194, height: 834 } });

  test("дії видно без прокручування, умови нижче прокручуються в панелі", async ({ page }) => {
    await openBuilder(page, [entry({ kind: "tv", season: 2 })]);
    await settled(page);
    expect((await box(check(page))).y + 47).toBeLessThanOrEqual(834);
    expect((await box(stop(page))).y + 47).toBeLessThanOrEqual(834);
    await expect(check(page)).toBeEnabled();
  });
});
