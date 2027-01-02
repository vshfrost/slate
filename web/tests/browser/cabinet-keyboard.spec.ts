import type { Locator, Page } from "@playwright/test";

import { mockAccount, mockSettings, openCabinet, openSettings, saveButton, sectionLink } from "./support/account";
import { expect, test } from "./support/test";
import { mockWall } from "./support/wall";

// Налаштування з клавіатури: усі дії досяжні, фокус видно, кнопки-значки мають назви, цілі для дотику від 44×44.

const SECTIONS = ["Мови пошуку", "Якість відтворення", "Ліміти завантажень", "Розклад перевірок", "Трекери", "Сервіси", "Стан системи"];

const controls = (main: Locator) => main.locator("button, a, input, select");

async function outline(node: Locator): Promise<{ style: string; width: number }> {
  return node.evaluate((element) => {
    const style = getComputedStyle(element);
    return { style: style.outlineStyle, width: parseFloat(style.outlineWidth) };
  });
}

test("шестерня доступна з клавіатури, Enter відкриває налаштування, фокус видно", async ({ page }) => {
  await mockWall(page, []);
  await mockAccount(page);
  await mockSettings(page);
  await page.goto("/");
  const gear = page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Налаштування", exact: true });
  await gear.focus();
  const ring = await outline(gear);
  expect(ring.style).not.toBe("none");
  expect(ring.width).toBeGreaterThanOrEqual(2);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL("/settings/languages");
  await expect(page.getByRole("heading", { level: 2, name: "Мови пошуку", exact: true })).toBeVisible();
});

test("розділи перемикаються з клавіатури: Tab доходить до меню розділів, Enter відкриває розділ", async ({ page }) => {
  await openCabinet(page);
  await openSettings(page);
  const target = sectionLink(page, "Розклад перевірок");
  await target.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 2, name: "Розклад перевірок", exact: true })).toBeVisible();
  await expect(target).toHaveAttribute("aria-current", "page");
  await expect(page).toHaveURL("/settings/schedule");
});

test("Tab проходить усі керування розділу по черзі, і в кожного видно фокус", async ({ page }) => {
  await openCabinet(page);
  const main = await openSettings(page, "Мови пошуку");
  const total = await controls(main).count();
  expect(total).toBeGreaterThan(10);
  await sectionLink(page, "Мови пошуку").focus();
  const seen = new Set<string>();
  for (let step = 0; step < total + 3; step += 1) {
    await page.keyboard.press("Tab");
    const focused = page.locator(":focus");
    if ((await focused.count()) === 0) break;
    const inside = await focused.evaluate((node) => node.closest("main") !== null);
    if (!inside) continue;
    const ring = await outline(focused);
    expect(ring.style).not.toBe("none");
    expect(ring.width).toBeGreaterThanOrEqual(2);
    seen.add((await focused.getAttribute("aria-label")) ?? (await focused.textContent()) ?? "");
  }
  for (const name of ["Вище Російська", "Нижче Українська", "Прибрати Російська", "Додати мову"]) expect(seen, name).toContain(name);
});

test("усі дії з клавіатури: перевпорядкувати мову, змінити час і зберегти", async ({ page }) => {
  await mockWall(page, []);
  const { saved } = await openCabinet(page);
  await openSettings(page);
  await page.getByRole("button", { name: "Нижче Українська", exact: true }).focus();
  await page.keyboard.press("Enter");
  await sectionLink(page, "Якість відтворення").focus();
  await page.keyboard.press("Enter");
  await page.getByRole("switch", { name: "Показувати екранки" }).focus();
  await page.keyboard.press("Space");
  await expect(page.getByRole("switch", { name: "Показувати екранки" })).toBeChecked();
  await sectionLink(page, "Розклад перевірок").focus();
  await page.keyboard.press("Enter");
  const time = page.getByRole("textbox", { name: "Лист очікування · час 1" });
  await time.focus();
  await page.keyboard.press("Control+A");
  await page.keyboard.type("07:45");
  await saveButton(page).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL("/");
  expect(saved).toHaveLength(1);
  expect(saved[0]).toMatchObject({ languages: ["ru", "uk"], screeners: true, wait_times: ["07:45", "18:00"] });
});

test("у питанні про вихід фокус у вікні, Tab не виходить за нього, Escape повертає фокус на кнопку", async ({ page }) => {
  await mockWall(page, []);
  await openCabinet(page);
  await openSettings(page, "Ліміти завантажень");
  await page.getByRole("textbox", { name: "Ліміт скачувань, ГБ" }).fill("90");
  const back = page.getByRole("navigation", { name: "Меню" }).getByRole("button", { name: "Налаштування", exact: true });
  await back.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Незбережені зміни" });
  await expect(dialog).toBeVisible();
  for (let step = 0; step < 8; step += 1) {
    await page.keyboard.press("Tab");
    expect(await page.locator(":focus").evaluate((node) => node.closest("[role=dialog]") !== null)).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(back).toBeFocused();
});

async function everyControlHasName(page: Page, where: string): Promise<void> {
  const nodes = await controls(page.getByRole("main")).all();
  expect(nodes.length, where).toBeGreaterThan(0);
  for (const node of nodes) await expect(node, where).toHaveAccessibleName(/\S/);
}

test("кнопки-значки мають назви, іконки приховані від скрінрідера, в усіх розділах", async ({ page }) => {
  await openCabinet(page);
  await everyControlHasName(page, "стан системи");
  for (const section of SECTIONS) {
    await openSettings(page, section);
    await everyControlHasName(page, section);
    const icons = await page.getByRole("main").locator("svg").evaluateAll((nodes) => nodes.map((svg) => ({ hidden: svg.getAttribute("aria-hidden"), external: svg.querySelector("use, image") !== null })));
    for (const icon of icons) expect(icon).toEqual({ hidden: "true", external: false });
  }
});

test("цілі для дотику в налаштуваннях від 44×44, на 834×1194 і 1194×834", async ({ page }) => {
  await openCabinet(page);
  const small = () =>
    page.evaluate(() => {
      const nodes = [...document.querySelectorAll<HTMLElement>("main button, main a, main input:not([type=checkbox]), main select")];
      return nodes
        .map((node) => ({ name: node.getAttribute("aria-label") ?? node.textContent, box: node.getBoundingClientRect() }))
        .filter(({ box }) => box.width > 0 && (box.width < 44 || box.height < 44))
        .map(({ name, box }) => `${name}: ${String(Math.round(box.width))}×${String(Math.round(box.height))}`);
    });
  for (const size of [{ width: 834, height: 1194 }, { width: 1194, height: 834 }]) {
    await page.setViewportSize(size);
    await openSettings(page, "Стан системи");
    expect(await small(), `${String(size.width)}×${String(size.height)} стан системи`).toEqual([]);
    for (const section of SECTIONS) {
      await openSettings(page, section);
      expect(await small(), `${String(size.width)}×${String(size.height)} ${section}`).toEqual([]);
    }
  }
});
