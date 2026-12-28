import type { Locator, Page } from "@playwright/test";

import { stopClock } from "./support/page";
import { expect, test } from "./support/test";
import { entry, openWaitlist } from "./support/waitlist";

// Лист очікування як у макеті (docs/web-board, «Лист очікування»), частина 1: вступ, відлік і хвилі.
// Числа — обчислені стилі при 1440×900, допуск ±2 px.

test.use({ viewport: { width: 1440, height: 900 } });

const style = (node: Locator, props: string[]): Promise<Record<string, string>> =>
  node.evaluate((element, names) => {
    const computed = getComputedStyle(element);
    return Object.fromEntries(names.map((name) => [name, computed.getPropertyValue(name)]));
  }, props);
const px = (value: string | undefined): number => Number.parseFloat(value ?? "");
const within = (value: number, expected: number, tolerance = 2): void => {
  expect(Math.abs(value - expected), `${String(value)} ≠ ${String(expected)}`).toBeLessThanOrEqual(tolerance);
};
const box = async (node: Locator) => {
  const found = await node.boundingBox();
  if (found === null) throw new Error("елемента не видно");
  return found;
};

const heading = (page: Page) => page.getByRole("heading", { level: 1, name: "Лист очікування" });
const intro = (page: Page) => page.getByText("Шукаємо роздачі за твоїми умовами.");
const countdown = (page: Page) => page.getByRole("button", { name: /^До перевірки/ });
const figure = (page: Page) => countdown(page).locator("[data-timer]");
const caption = (page: Page) => countdown(page).locator("[data-caption]");
const when = (page: Page) => countdown(page).locator("[data-when]");
const waves = (page: Page) => page.locator("[data-waves]");

test.describe("вступ", () => {
  test("заголовок — Manrope 700, 42,7 px", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    const css = await style(heading(page), ["font-family", "font-weight", "font-size"]);
    expect(css["font-family"]).toContain("Manrope");
    expect(css["font-weight"]).toBe("700");
    within(px(css["font-size"]), 42.7);
  });

  test("опис — Inter 27 px, колір #bfbfc7", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    const css = await style(intro(page), ["font-family", "font-size", "color"]);
    expect(css["font-family"]).toContain("Inter");
    within(px(css["font-size"]), 27);
    expect(css["color"]).toBe("rgb(191, 191, 199)");
  });
});

test.describe("відлік", () => {
  test("праворуч від вступу, Manrope 500, 95 px, #c6a6ff, цифри однакової ширини", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    await expect(figure(page)).toBeVisible();
    const css = await style(figure(page), ["font-family", "font-weight", "font-size", "color", "font-variant-numeric"]);
    expect(css["font-family"]).toContain("Manrope");
    expect(css["font-weight"]).toBe("500");
    within(px(css["font-size"]), 95);
    expect(css["color"]).toBe("rgb(198, 166, 255)");
    expect(css["font-variant-numeric"]).toContain("tabular-nums");
    const text = await box(intro(page));
    const clock = await box(countdown(page));
    expect(clock.x).toBeGreaterThanOrEqual(text.x + text.width);
  });

  test("над цифрами «До перевірки», під ними день і час", async ({ page }) => {
    await stopClock(page);
    await openWaitlist(page, [entry()]);
    await expect(caption(page)).toHaveText("До перевірки");
    await expect(when(page)).toHaveText(/^(Сьогодні|Завтра) о \d\d:\d\d$/);
    const top = await box(caption(page));
    const middle = await box(figure(page));
    const bottom = await box(when(page));
    expect(top.y + top.height).toBeLessThanOrEqual(middle.y + 1);
    expect(middle.y + middle.height).toBeLessThanOrEqual(bottom.y + 1);
  });

  test("відлік іде щосекунди", async ({ page }) => {
    await stopClock(page);
    await openWaitlist(page, [entry()]);
    await expect(figure(page)).toHaveText("00:30:00");
    await page.clock.runFor(5000);
    await expect(figure(page)).toHaveText("00:29:55");
  });
});

test.describe("хвилі", () => {
  const stops = (page: Page) => waves(page).locator("linearGradient stop").evaluateAll((nodes) => nodes.map((node) => node.getAttribute("stop-color")));
  const filled = (page: Page) => waves(page).locator("clipPath rect").evaluate((node) => Number(node.getAttribute("width")));

  test("на всю ширину під вступом", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    const strip = await box(waves(page));
    within(strip.width, 1440);
    expect(strip.x).toBeLessThanOrEqual(1);
    for (const above of [heading(page), intro(page), countdown(page)]) {
      const found = await box(above);
      expect(strip.y).toBeGreaterThanOrEqual(found.y + found.height - 2);
    }
  });

  test("градієнт #8444f4 → #d5bbff → #9556ff", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    expect(await stops(page)).toEqual(["#8444f4", "#d5bbff", "#9556ff"]);
  });

  test("заповнення спадає, чим ближче перевірка", async ({ page }) => {
    await stopClock(page);
    await openWaitlist(page, [entry()]);
    await expect(figure(page)).toHaveText("00:30:00");
    const before = await filled(page);
    expect(before).toBeGreaterThan(0);
    await page.clock.runFor(600_000);
    await expect(figure(page)).toHaveText("00:20:00");
    expect(await filled(page)).toBeLessThan(before);
  });

  test("порожній лист: відлік і хвилі лишаються, текст веде до пошуку", async ({ page }) => {
    await openWaitlist(page, []);
    await expect(countdown(page)).toBeVisible();
    await expect(waves(page)).toBeVisible();
    await expect(page.getByRole("status")).toContainText("пошук");
  });
});

test.describe("додати без форми", () => {
  test("форми «Назва» і «Знайти» на сторінці нема", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    await expect(page.getByRole("textbox", { name: "Назва" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Знайти", exact: true })).toHaveCount(0);
    await expect(page.locator("form")).toHaveCount(0);
  });

  test("порожній лист теж без форми", async ({ page }) => {
    await openWaitlist(page, []);
    await expect(page.getByRole("textbox", { name: "Назва" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Знайти", exact: true })).toHaveCount(0);
  });
});
