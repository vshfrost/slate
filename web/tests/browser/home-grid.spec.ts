import type { Locator, Page } from "@playwright/test";

import { stopClock } from "./support/page";
import { expect, test } from "./support/test";
import { item, items, mockWall, wallLinks, wallPart } from "./support/wall";

// Головна: сітка з чотирьох постерів, порції по 24, збої й заглушка постера (docs/web-board, «Стіна»).

type Box = { x: number; y: number; width: number; height: number };

async function box(locator: Locator): Promise<Box> {
  const found = await locator.boundingBox();
  if (found === null) throw new Error("Елемента нема на екрані");
  return found;
}

const scrollBottom = (page: Page) =>
  page.evaluate(() => {
    window.scrollTo(0, document.documentElement.scrollHeight);
  });

const SIZES = [
  [834, 1194],
  [1194, 834],
  [1440, 900],
  [2560, 1440],
] as const;
for (const [width, height] of SIZES) {
  test(`${String(width)}×${String(height)}: чотири постери в ряд, проміжок 5 px, без горизонтального прокручування`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await mockWall(page, items(24));
    await page.goto("/");
    const cards = wallLinks(page);
    await expect(cards).toHaveCount(24);
    const first = await box(cards.nth(0));
    const fourth = await box(cards.nth(3));
    const fifth = await box(cards.nth(4));
    expect(fourth.y).toBeCloseTo(first.y, 0);
    expect(fifth.x).toBeCloseTo(first.x, 0);
    expect(fifth.y).toBeGreaterThan(first.y + first.height);
    expect(fifth.y - (first.y + first.height)).toBeCloseTo(5, 0);
    const second = await box(cards.nth(1));
    expect(second.x - (first.x + first.width)).toBeCloseTo(5, 0);
    expect(first.height / first.width).toBeCloseTo(1.5, 1);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(0);
  });
}

test("перша порція — 24 тайтли: limit=24 і offset=0", async ({ page }) => {
  const requests = await mockWall(page, items(60));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(24);
  expect(requests[0]?.searchParams.get("limit")).toBe("24");
  expect(requests[0]?.searchParams.get("offset")).toBe("0");
});

test("збій наступної порції → показане лишається, «Повторити» дописує її без дублів", async ({ page }) => {
  let fail = true;
  await mockWall(page, (url) => {
    if (url.searchParams.get("offset") === "24" && fail) return { status: 500, json: { code: "internal_error" } };
    return wallPart(url, items(60));
  });
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(24);
  await scrollBottom(page);
  const alert = page.getByRole("alert");
  await expect(alert).toContainText("Не вдалося підвантажити");
  await expect(wallLinks(page)).toHaveCount(24);
  fail = false;
  await alert.getByRole("button", { name: "Повторити" }).click();
  await expect(wallLinks(page)).toHaveCount(48);
  const hrefs = await wallLinks(page).evaluateAll((nodes) => nodes.map((node) => node.getAttribute("href")));
  expect(new Set(hrefs).size).toBe(48);
});

test("тайтл додали, доки гортали: наступна порція починається з повтору → на стіні кожен тайтл один раз", async ({ page }) => {
  const all = items(60);
  await mockWall(page, (url) => {
    // Другу порцію віддаємо вже після появи нового тайтла на початку: усе зсунулось на одного.
    if (url.searchParams.get("offset") === "24") return wallPart(url, [item(0), ...all]);
    return wallPart(url, all);
  });
  await stopClock(page);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(24);
  await scrollBottom(page);
  // 24 + 24 з одним повтором: «Тайтл 24» вже на стіні.
  await expect(wallLinks(page)).toHaveCount(47);
  const hrefs = await wallLinks(page).evaluateAll((nodes) => nodes.map((node) => node.getAttribute("href")));
  expect(new Set(hrefs).size).toBe(hrefs.length);
});

test("постера нема → заглушка тих самих пропорцій, назва в alt і в імені картки лише раз", async ({ page }) => {
  await mockWall(page, [item(1, { title: "Дюна", poster: null }), item(2, { title: "Матриця" })]);
  await page.goto("/");
  const link = wallLinks(page).nth(0);
  const placeholder = link.getByRole("img", { name: "Дюна" });
  await expect(placeholder).toBeVisible();
  await expect(placeholder).toHaveAttribute("src", /no-poster/);
  const frame = await box(link);
  const picture = await box(placeholder);
  expect(frame.height / frame.width).toBeCloseTo(1.5, 1);
  expect(picture.width).toBeCloseTo(frame.width, 0);
  expect(picture.height).toBeCloseTo(frame.height, 0);
  await expect(link).toHaveAccessibleName("Дюна Недоступно");
  const other = await box(wallLinks(page).nth(1));
  expect(other.width).toBeCloseTo(frame.width, 0);
  expect(other.height).toBeCloseTo(frame.height, 0);
});

test("постер не завантажився → на його місці заглушка, пропорції й назва збережені", async ({ page }) => {
  await mockWall(page, [item(1, { title: "Дюна" })]);
  await page.route(
    (url) => url.pathname === "/works/w1/poster",
    (route) => route.abort(),
  );
  await page.goto("/");
  const link = wallLinks(page);
  const placeholder = link.getByRole("img", { name: "Дюна" });
  await expect(placeholder).toHaveAttribute("src", /no-poster/);
  const frame = await box(link);
  const picture = await box(placeholder);
  expect(frame.height / frame.width).toBeCloseTo(1.5, 1);
  expect(picture.height).toBeCloseTo(frame.height, 0);
  await expect(link).toHaveAccessibleName("Дюна Недоступно");
});

test("довга назва не ламає плитку: пропорції, сітка й ширина сторінки ті самі, назва в межах плитки", async ({ page }) => {
  const long = "Надзвичайно довга назва фільму без жодного розумного місця для переносу ".repeat(6) + "Суперкаліфрагілістікекспіалідошес".repeat(4);
  await page.setViewportSize({ width: 1194, height: 834 });
  await mockWall(page, [item(1, { title: long }), ...items(7).slice(1)]);
  await page.goto("/");
  const cards = wallLinks(page);
  await expect(cards).toHaveCount(7);
  const first = await box(cards.nth(0));
  const second = await box(cards.nth(1));
  expect(first.height / first.width).toBeCloseTo(1.5, 1);
  expect(second.x - (first.x + first.width)).toBeCloseTo(5, 0);
  expect(second.width).toBeCloseTo(first.width, 0);
  await cards.nth(0).hover();
  const title = await box(cards.nth(0).locator(".wall-title"));
  expect(title.x).toBeGreaterThanOrEqual(first.x - 0.5);
  expect(title.x + title.width).toBeLessThanOrEqual(first.x + first.width + 0.5);
  expect(title.y).toBeGreaterThanOrEqual(first.y - 0.5);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});
