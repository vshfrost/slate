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

const mark = (card: Locator) => card.locator(".wall-mark");

test.describe("значки", () => {
  test("скачується → іконка download-simple і смуга прогресу 4 px з заповненням за відсотком", async ({ page }) => {
    await open(page, { downloading: 42 });
    const card = wallLinks(page).nth(0);
    await expect(card.getByRole("img", { name: "Скачується, 42%" })).toBeVisible();
    await expect(mark(card).locator('[data-icon="download-simple"]')).toBeVisible();
    const track = card.locator(".wall-meter");
    const fill = card.locator(".wall-meter-fill");
    const frame = await box(card);
    const bar = await box(track);
    expect(bar.height).toBeCloseTo(4, 0);
    expect(frame.y + frame.height - (bar.y + bar.height)).toBeCloseTo(7, 0);
    expect((await box(fill)).width / bar.width).toBeCloseTo(0.42, 1);
  });

  test("помилка → та сама іконка на червонуватому тлі, warning-circle у правому верхньому куті", async ({ page }) => {
    await open(page, { problem: { kind: "error", reason: "qBittorrent: помилка" } });
    const card = wallLinks(page).nth(0);
    const badge = card.getByRole("img", { name: "Помилка скачування" });
    await expect(badge).toBeVisible();
    await expect(badge.locator('[data-icon="download-simple"]')).toBeVisible();
    const warning = badge.locator('[data-icon="warning-circle"]');
    await expect(warning).toBeVisible();
    const frame = await box(badge);
    const small = await box(warning);
    expect(small.x + small.width / 2).toBeGreaterThan(frame.x + frame.width / 2);
    expect(small.y + small.height / 2).toBeLessThan(frame.y + frame.height / 2);
    await expect(badge).toHaveCSS("background-color", /^rgba\(80, 28, 36/);
    await expect(badge).toHaveCSS("color", "rgb(255, 181, 175)");
    await expect(card.locator(".wall-meter")).toHaveCount(0);
  });

  test("переглянуто → check", async ({ page }) => {
    await open(page, { available: true, watched: true });
    const badge = wallLinks(page).nth(0).getByRole("img", { name: "Переглянуто" });
    await expect(badge.locator('[data-icon="check"]')).toBeVisible();
  });

  test("значок внизу ліворуч: розмір clamp(30px, 2.7vw, 46px), відступ зліва clamp(10px, 1.1vw, 22px), знизу 18 px", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await open(page, { available: true, watched: true });
    const card = wallLinks(page).nth(0);
    const frame = await box(card);
    const badge = await box(card.getByRole("img", { name: "Переглянуто" }));
    expect(badge.width).toBeCloseTo(38.88, 0);
    expect(badge.height).toBeCloseTo(38.88, 0);
    expect(badge.x - frame.x).toBeCloseTo(15.84, 0);
    expect(frame.y + frame.height - (badge.y + badge.height)).toBeCloseTo(18, 0);
  });

  for (const [what, patch, name] of [
    ["ще не відкрито", { unopened: true }, "Нове"],
    ["нові серії", { new_episodes: true }, "Нові серії"],
  ] as const) {
    test(`${what} → крапка 13 px без числа`, async ({ page }) => {
      await open(page, { available: true, ...patch });
      const dot = wallLinks(page).nth(0).getByRole("img", { name });
      await expect(dot).toBeVisible();
      await expect(dot).toHaveText("");
      const size = await box(dot);
      expect(size.width).toBeCloseTo(13, 0);
      expect(size.height).toBeCloseTo(13, 0);
      await expect(dot).toHaveCSS("background-color", "rgb(197, 154, 255)");
      await expect(dot).toHaveCSS("border-radius", "50%");
    });
  }

  test("нове й нові серії виглядають однаково", async ({ page }) => {
    await open(page, { available: true, unopened: true }, { available: true, new_episodes: true });
    const [a, b] = [wallLinks(page).nth(0).locator(".wall-mark"), wallLinks(page).nth(1).locator(".wall-mark")];
    await expect(a).toBeVisible();
    await expect(b).toBeVisible();
    for (const property of ["background-color", "box-shadow", "width", "height", "border-radius"]) {
      const one = await a.evaluate((node, name) => getComputedStyle(node).getPropertyValue(name), property);
      const two = await b.evaluate((node, name) => getComputedStyle(node).getPropertyValue(name), property);
      expect(one, property).toBe(two);
    }
  });

  test("показується один значок: помилка над скачуванням, скачування над крапкою, крапка над «переглянуто»", async ({ page }) => {
    await open(
      page,
      { available: true, watched: true, unopened: true, downloading: 30, problem: { kind: "stalled", reason: "нема даних понад 30 хв" } },
      { available: true, watched: true, unopened: true, downloading: 30 },
      { available: true, watched: true, unopened: true },
      { available: true, watched: true },
    );
    const names = ["Помилка скачування", "Скачується, 30%", "Нове", "Переглянуто"];
    for (const [n, name] of names.entries()) {
      const badges = wallLinks(page).nth(n).getByRole("img");
      await expect(badges).toHaveCount(1);
      await expect(badges).toHaveAccessibleName(name);
    }
  });

  test("без стану → без значків", async ({ page }) => {
    await open(page, { available: true });
    await expect(wallLinks(page).nth(0).getByRole("img")).toHaveCount(0);
  });

  test("відкрито картку → крапка нового зникає, тайтл на стіні лишається", async ({ page }) => {
    await mockWall(page, [item(1, { title: "Дюна", available: true, unopened: true })]);
    await mockGet(page, "/board/titles/w1", { json: cardOf({ id: "w1", title: "Дюна", available: false }) });
    await page.goto("/");
    const card = wallLinks(page);
    await expect(card.getByRole("img", { name: "Нове" })).toBeVisible();
    await card.click();
    await expect(page.getByRole("heading", { level: 1, name: "Дюна" })).toBeVisible();
    await page.getByRole("region", { name: "Картка тайтла" }).getByRole("button", { name: "Закрити" }).click();
    await expect(card).toBeVisible();
    await expect(card.getByRole("img", { name: "Нове" })).toHaveCount(0);
  });
});

test.describe("історичний тайтл", () => {
  test("приглушений і без значків, навіть переглянутий; доступний — у повному кольорі", async ({ page }) => {
    await open(page, { available: false, watched: true }, { available: true });
    const history = wallLinks(page).nth(0);
    await expect(history.getByRole("img")).toHaveCount(0);
    await expect(history.locator(".wall-poster")).toHaveCSS("filter", "saturate(0.38) brightness(0.76)");
    // Картка відкрита, стіна під нею схована від читача екрана: беремо плитку за класом.
    await expect(page.locator(".wall-card").nth(1).locator(".wall-poster")).toHaveCSS("filter", "saturate(1)");
  });
});

test.describe("наведення й фокус", () => {
  async function resting(card: Locator): Promise<void> {
    await expect(card.locator(".wall-title")).toHaveCSS("opacity", "0");
    await expect(mark(card)).toHaveCSS("opacity", "1");
  }

  test("наведення → назва замість значків, решта стіни темнішає, після відведення значки повертаються", async ({ page }) => {
    await open(page, { available: true, watched: true, title: "Дюна", year: 2021 }, { available: true, title: "Матриця" });
    const [first, second] = [wallLinks(page).nth(0), wallLinks(page).nth(1)];
    await resting(first);
    await first.hover();
    await expect(first.locator(".wall-title")).toHaveCSS("opacity", "1");
    await expect(first.locator(".wall-title")).toContainText("Дюна");
    await expect(first.locator(".wall-title")).toContainText("2021");
    await expect(mark(first)).toHaveCSS("opacity", "0");
    await expect(second.locator(".wall-poster")).toHaveCSS("filter", "saturate(1) brightness(0.78)");
    await expect(first.locator(".wall-poster")).toHaveCSS("filter", "saturate(1)");
    await awayFromWall(page);
    await resting(first);
    await expect(second.locator(".wall-poster")).toHaveCSS("filter", "saturate(1)");
  });

  test("наведення на скачування ховає і смугу прогресу", async ({ page }) => {
    await open(page, { downloading: 30 });
    const card = wallLinks(page).nth(0);
    await expect(card.locator(".wall-meter")).toHaveCSS("opacity", "1");
    await card.hover();
    await expect(card.locator(".wall-meter")).toHaveCSS("opacity", "0");
    await expect(card.locator(".wall-mark")).toHaveCSS("opacity", "0");
  });

  test("фокус із клавіатури → те саме, що наведення; зі зняттям фокуса значки повертаються", async ({ page }) => {
    await open(page, { available: true, watched: true, title: "Дюна" }, { available: true, title: "Матриця" });
    const card = wallLinks(page).nth(0);
    await resting(card);
    await page.getByRole("link", { name: "Налаштування" }).focus();
    await page.keyboard.press("Tab");
    await expect(card).toBeFocused();
    await expect(card.locator(".wall-title")).toHaveCSS("opacity", "1");
    await expect(mark(card)).toHaveCSS("opacity", "0");
    await expect(wallLinks(page).nth(1).locator(".wall-poster")).toHaveCSS("filter", "saturate(1) brightness(0.78)");
    await expect(card).toHaveCSS("outline-style", "solid");
    await page.keyboard.press("Tab");
    await expect(card).not.toBeFocused();
    await resting(card);
  });
});

test.describe("дотик", () => {
  test.use({ hasTouch: true, isMobile: true, viewport: { width: 834, height: 1194 } });

  test("без наведення значки на місці, доступний тайтл має підказку «play», історичний — ні", async ({ page }) => {
    await mockWall(page, [item(1, { available: true, watched: true }), item(2, { available: false, watched: true }), item(3, { available: false, downloading: 20 })]);
    await page.goto("/");
    await expect(wallLinks(page)).toHaveCount(3);
    const [available, history, loading] = [wallLinks(page).nth(0), wallLinks(page).nth(1), wallLinks(page).nth(2)];
    await expect(mark(available)).toHaveCSS("opacity", "1");
    await expect(loading.locator(".wall-meter")).toHaveCSS("opacity", "1");
    await expect(available.locator('[data-icon="play"]')).toBeVisible();
    await expect(history.locator('[data-icon="play"]')).toHaveCount(0);
    await expect(loading.locator('[data-icon="play"]')).toHaveCount(0);
  });

  test("після дотику значки й постери лишаються як були", async ({ page }) => {
    await mockWall(page, [item(1, { available: true, watched: true }), item(2, { available: true })]);
    await mockGet(page, "/board/titles/w1", { json: cardOf({ id: "w1", available: false }) });
    await page.goto("/");
    await wallLinks(page).nth(0).tap();
    await expect(page).toHaveURL(/\/title\/w1$/);
    // Картка відкрита, стіна під нею схована від читача екрана: беремо плитку за класом.
    await expect(page.locator(".wall-card").nth(1).locator(".wall-poster")).toHaveCSS("filter", "saturate(1)");
  });
});
