import type { Locator, Page } from "@playwright/test";

import { sectionIndex, sectionLink } from "./support/account";
import { box, css, openSection, SECTION_NAMES, SIZES } from "./support/look";
import { expect, test } from "./support/test";

// Вигляд налаштувань: розміри вікна, цілі для дотику, контраст, фокус. Числа макета — settings-look*.spec.ts.

const main = (page: Page) => page.getByRole("main");

// Текст, що виходить за вікно чи обрізаний своєю коробкою.
const clipped = (page: Page): Promise<string[]> =>
  page.evaluate(() => {
    const found: string[] = [];
    for (const node of document.querySelectorAll<HTMLElement>("main *")) {
      const own = [...node.childNodes].some((child) => child.nodeType === Node.TEXT_NODE && (child.textContent ?? "").trim() !== "");
      if (!own) continue;
      const rect = node.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) continue;
      const label = node.textContent.trim().slice(0, 30);
      if (rect.right > window.innerWidth + 1 || rect.left < -1) found.push(`${label}: поза вікном`);
      const hidden = getComputedStyle(node).overflowX !== "visible";
      if (hidden && node.scrollWidth > node.clientWidth + 1) found.push(`${label}: обрізано`);
    }
    return found;
  });

for (const size of SIZES) {
  test(`${String(size.width)}×${String(size.height)}: усі розділи без горизонтального прокручування й обрізаного тексту, цілі від 44×44`, async ({ page }) => {
    await page.setViewportSize(size);
    await openSection(page, "Мови пошуку");
    for (const section of SECTION_NAMES) {
      await sectionLink(page, section).click();
      await expect(page.getByRole("heading", { level: 2, name: section, exact: true })).toBeVisible();
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(wide, `${section}: прокручування вбік`).toBeLessThanOrEqual(0);
      expect(await clipped(page), section).toEqual([]);
      const small = await page.evaluate(() =>
        [...document.querySelectorAll<HTMLElement>("main button, main a, main select, main input:not([type=checkbox]), main label:has(input)")]
          .map((node) => ({ name: node.getAttribute("aria-label") ?? node.textContent.slice(0, 30), rect: node.getBoundingClientRect() }))
          .filter(({ rect }) => rect.width > 0 && (rect.width < 44 || rect.height < 44))
          .map(({ name, rect }) => `${name}: ${String(Math.round(rect.width))}×${String(Math.round(rect.height))}`),
      );
      expect(small, section).toEqual([]);
    }
  });
}

test("834×1194: список розділів і вміст не накладаються", async ({ page }) => {
  await page.setViewportSize({ width: 834, height: 1194 });
  await openSection(page, "Мови пошуку");
  for (const section of SECTION_NAMES) {
    await sectionLink(page, section).click();
    await expect(page.getByRole("heading", { level: 2, name: section, exact: true })).toBeVisible();
    const list = await box(sectionIndex(page));
    const title = await box(page.getByRole("heading", { level: 2, name: section, exact: true }));
    const apart = list.x + list.width <= title.x + 1 || list.y + list.height <= title.y + 1;
    expect(apart, section).toBe(true);
  }
});

// Контраст за WCAG: текст проти #19191c, на якому лежить кабінет.
const contrast = (page: Page): Promise<string[]> =>
  page.evaluate(() => {
    const light = (channel: number) => {
      const value = channel / 255;
      return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
    };
    const lum = (rgb: number[]) => 0.2126 * light(rgb[0] ?? 0) + 0.7152 * light(rgb[1] ?? 0) + 0.0722 * light(rgb[2] ?? 0);
    const back = lum([25, 25, 28]);
    const bad: string[] = [];
    for (const node of document.querySelectorAll<HTMLElement>("main *")) {
      const own = [...node.childNodes].some((child) => child.nodeType === Node.TEXT_NODE && (child.textContent ?? "").trim() !== "");
      if (!own || node.getBoundingClientRect().width === 0) continue;
      const style = getComputedStyle(node);
      if ((node as HTMLInputElement).disabled || node.closest("button:disabled") !== null) continue;
      const parts = /rgba?\(([^)]+)\)/.exec(style.color)?.[1]?.split(",").map((part) => parseFloat(part)) ?? [];
      const ratio = (lum(parts) + 0.05) / (back + 0.05);
      if (ratio < 4.5) bad.push(`${node.textContent.trim().slice(0, 30)}: ${ratio.toFixed(2)}`);
    }
    return bad;
  });

test("контраст тексту від 4.5:1 у кожному розділі, і в списку розділів, де поточний білий, а решта #93919d", async ({ page }) => {
  await openSection(page, "Мови пошуку");
  for (const section of SECTION_NAMES) {
    await sectionLink(page, section).click();
    await expect(page.getByRole("heading", { level: 2, name: section, exact: true })).toBeVisible();
    expect(await contrast(page), section).toEqual([]);
  }
});

const ring = (locator: Locator) => css(locator, ["outline-style", "outline-width"]);

test("фокус видно: розділ, мова, перемикач, поле", async ({ page }) => {
  await openSection(page, "Мови пошуку");
  const body = main(page);
  const targets = [sectionLink(page, "Трекери"), body.getByRole("button", { name: "Нижче Українська", exact: true })];
  for (const target of targets) {
    await target.focus();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Tab");
    const look = await ring(target);
    expect(look["outline-style"]).not.toBe("none");
    expect(parseFloat(look["outline-width"] ?? "0")).toBeGreaterThanOrEqual(2);
  }
  await sectionLink(page, "Якість відтворення").click();
  const toggle = body.getByRole("switch", { name: "Показувати екранки", exact: true });
  await toggle.focus();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Tab");
  expect(parseFloat((await ring(toggle))["outline-width"] ?? "0")).toBeGreaterThanOrEqual(2);
  await sectionLink(page, "Ліміти завантажень").click();
  const field = body.getByRole("textbox", { name: "Ліміт скачувань, ГБ" });
  await field.focus();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Tab");
  expect(parseFloat((await ring(field))["outline-width"] ?? "0")).toBeGreaterThanOrEqual(2);
});

test("перемикачі — свої повзунки 56×32, а не системні прапорці", async ({ page }) => {
  await openSection(page, "Якість відтворення");
  const toggles = await main(page).getByRole("switch").all();
  expect(toggles).toHaveLength(4);
  for (const toggle of toggles) {
    const look = await css(toggle, ["appearance", "width", "height"]);
    expect(look["appearance"]).toBe("none");
    expect(look["width"]).toBe("56px");
    expect(look["height"]).toBe("32px");
  }
});
