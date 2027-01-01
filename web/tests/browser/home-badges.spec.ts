import type { Locator, Page } from "@playwright/test";

import { cardOf } from "./support/title";
import { expect, mockGet, test } from "./support/test";
import { item, mockWall, wallLinks } from "./support/wall";

// Значки на постері, наведення, фокус і дотик (docs/web-board, «Стіна»): так, як їх рахує браузер.

type Box = { x: number; y: number; width: number; height: number };

async function box(locator: Locator): Promise<Box> {
  const found = await locator.boundingBox();
  if (found === null) throw new Error("Елемента нема на екрані");
  return found;
}

// Вказівник Chromium від початку в куті (0, 0), тобто на першій картці: відводимо його на меню.
async function awayFromWall(page: Page): Promise<void> {
  const menu = await box(page.getByRole("navigation", { name: "Меню" }));
  await page.mouse.move(menu.x + menu.width / 2, menu.y + menu.height - 1);
}

async function open(page: Page, ...items: Parameters<typeof item>[1][]): Promise<void> {
  await mockWall(page, items.map((patch, n) => item(n + 1, patch)));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(items.length);
  await awayFromWall(page);
}

const state = (card: Locator) => card.locator(".wall-state");

test.describe("напис стану", () => {
  test("скачується → «Завантажено 42%» з іконкою download-simple і смугою прогресу 4 px за відсотком", async ({ page }) => {
    await open(page, { downloading: 42 });
    const card = wallLinks(page).nth(0);
    await expect(state(card)).toHaveText("Завантажено 42%");
    await expect(state(card).locator('[data-icon="download-simple"]')).toBeVisible();
    const track = card.locator(".wall-meter");
    const fill = card.locator(".wall-meter-fill");
    const frame = await box(card);
    const bar = await box(track);
    expect(bar.height).toBeCloseTo(4, 0);
    expect(frame.y + frame.height - (bar.y + bar.height)).toBeCloseTo(7, 0);
    expect((await box(fill)).width / bar.width).toBeCloseTo(0.42, 1);
  });

  test("помилка → «Збій завантаження» з warning-circle на червонуватому тлі, смуги нема", async ({ page }) => {
    await open(page, { problem: { kind: "error", reason: "qBittorrent: помилка" } });
    const card = wallLinks(page).nth(0);
    await expect(state(card)).toHaveText("Збій завантаження");
    await expect(state(card).locator('[data-icon="warning-circle"]')).toBeVisible();
    await expect(state(card)).toHaveCSS("background-color", /^rgba\(82, 28, 43/);
    await expect(state(card)).toHaveCSS("color", "rgb(255, 210, 212)");
    await expect(card.locator(".wall-meter")).toHaveCount(0);
  });

  test("переглянуто → «Переглянуто» з check", async ({ page }) => {
    await open(page, { available: true, watched: true });
    const card = wallLinks(page).nth(0);
    await expect(state(card)).toHaveText("Переглянуто");
    await expect(state(card).locator('[data-icon="check"]')).toBeVisible();
  });

  test("напис стоїть унизу ліворуч у межах плитки, його ліва межа збігається з підписом", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await open(page, { available: true, watched: true, title: "Дюна", year: 2021 });
    const card = wallLinks(page).nth(0);
    const frame = await box(card);
    const label = await box(state(card));
    const caption = await box(card.locator(".wall-name"));
    expect(label.x).toBeGreaterThan(frame.x);
    expect(label.x + label.width).toBeLessThanOrEqual(frame.x + frame.width);
    expect(label.y + label.height).toBeLessThanOrEqual(frame.y + frame.height);
    expect(frame.y + frame.height - (label.y + label.height)).toBeLessThan(40);
    expect(label.x).toBeCloseTo(caption.x, 0);
  });

  test("нове й нові серії виглядають однаково", async ({ page }) => {
    await open(page, { available: true, unopened: true }, { available: true, new_episodes: true });
    const [a, b] = [state(wallLinks(page).nth(0)), state(wallLinks(page).nth(1))];
    await expect(a).toHaveText("Нове");
    await expect(b).toHaveText("Нові серії");
    for (const property of ["background-color", "box-shadow", "height", "border-radius", "color"]) {
      const one = await a.evaluate((node, name) => getComputedStyle(node).getPropertyValue(name), property);
      const two = await b.evaluate((node, name) => getComputedStyle(node).getPropertyValue(name), property);
      expect(one, property).toBe(two);
    }
  });
});

test.describe("тайтл без роздачі", () => {
  test("приглушений, з написом «Недоступно» (переглянутий — «Переглянуто»); доступний — у повному кольорі", async ({ page }) => {
    await open(page, { available: false, watched: true }, { available: true }, { available: false });
    const history = wallLinks(page).nth(0);
    await expect(state(history)).toHaveText("Переглянуто");
    await expect(state(wallLinks(page).nth(2))).toHaveText("Недоступно");
    await expect(history.locator(".wall-poster")).toHaveCSS("filter", "saturate(0.38) brightness(0.76)");
    // Картка відкрита, стіна під нею схована від читача екрана: беремо плитку за класом.
    await expect(page.locator(".wall-card").nth(1).locator(".wall-poster")).toHaveCSS("filter", "saturate(1)");
  });
});

test.describe("наведення й фокус", () => {
  test("наведення → постер у кольорі, решта стіни темнішає; напис і підпис лишаються, після відведення все як було", async ({ page }) => {
    await open(page, { available: true, watched: true, title: "Дюна", year: 2021 }, { available: true, title: "Матриця" });
    const [first, second] = [wallLinks(page).nth(0), wallLinks(page).nth(1)];
    await first.hover();
    await expect(first.locator(".wall-title")).toHaveCSS("opacity", "1");
    await expect(state(first)).toHaveCSS("opacity", "1");
    await expect(second.locator(".wall-poster")).toHaveCSS("filter", "saturate(1) brightness(0.78)");
    await expect(first.locator(".wall-poster")).toHaveCSS("filter", "saturate(1)");
    await awayFromWall(page);
    await expect(second.locator(".wall-poster")).toHaveCSS("filter", "saturate(1)");
  });

  test("наведення на скачування лишає смугу прогресу на місці", async ({ page }) => {
    await open(page, { downloading: 30 });
    const card = wallLinks(page).nth(0);
    await card.hover();
    await expect(card.locator(".wall-meter")).toHaveCSS("opacity", "1");
    await expect(state(card)).toHaveCSS("opacity", "1");
  });

  test("фокус із клавіатури → те саме, що наведення", async ({ page }) => {
    await open(page, { available: true, watched: true, title: "Дюна" }, { available: true, title: "Матриця" });
    const card = wallLinks(page).nth(0);
    await page.getByRole("link", { name: "Налаштування" }).focus();
    await page.keyboard.press("Tab");
    await expect(card).toBeFocused();
    await expect(state(card)).toHaveCSS("opacity", "1");
    await expect(wallLinks(page).nth(1).locator(".wall-poster")).toHaveCSS("filter", "saturate(1) brightness(0.78)");
    await expect(card).toHaveCSS("outline-style", "solid");
    await page.keyboard.press("Tab");
    await expect(card).not.toBeFocused();
  });
});

test.describe("дотик", () => {
  test.use({ hasTouch: true, isMobile: true, viewport: { width: 834, height: 1194 } });

  test("без наведення напис стану й смуга на місці, доступний тайтл має підказку «play», історичний — ні", async ({ page }) => {
    await mockWall(page, [item(1, { available: true, watched: true }), item(2, { available: false, watched: true }), item(3, { available: false, downloading: 20 })]);
    await page.goto("/");
    await expect(wallLinks(page)).toHaveCount(3);
    const [available, history, loading] = [wallLinks(page).nth(0), wallLinks(page).nth(1), wallLinks(page).nth(2)];
    await expect(state(available)).toHaveCSS("opacity", "1");
    await expect(loading.locator(".wall-meter")).toHaveCSS("opacity", "1");
    await expect(available.locator('[data-icon="play"]')).toBeVisible();
    await expect(history.locator('[data-icon="play"]')).toHaveCount(0);
    await expect(loading.locator('[data-icon="play"]')).toHaveCount(0);
  });

  test("після дотику постери лишаються як були", async ({ page }) => {
    await mockWall(page, [item(1, { available: true, watched: true }), item(2, { available: true })]);
    await mockGet(page, "/board/titles/w1", { json: cardOf({ id: "w1", available: false }) });
    await page.goto("/");
    await wallLinks(page).nth(0).tap();
    await expect(page).toHaveURL(/\/title\/w1$/);
    // Картка відкрита, стіна під нею схована від читача екрана: беремо плитку за класом.
    await expect(page.locator(".wall-card").nth(1).locator(".wall-poster")).toHaveCSS("filter", "saturate(1)");
  });
});
