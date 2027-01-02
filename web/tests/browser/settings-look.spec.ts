import type { Page } from "@playwright/test";

import { sectionIndex, sectionLink, saveButton } from "./support/account";
import { alpha, box, css, GREY, LEAD, near, openSection, px, SECTION_NAMES, shown, WHITE } from "./support/look";
import { expect, test } from "./support/test";

// Вигляд налаштувань за макетом docs/web-board: список розділів, «Мови пошуку» і «Якість відтворення».
// Решта розділів — settings-look-sections.spec.ts, поведінка — settings-sections.spec.ts і settings-save.spec.ts.

test.use({ viewport: { width: 1440, height: 900 } });

const languageList = (page: Page) => page.getByRole("list", { name: "Мови пошуку" });
const index = (page: Page, name: string) => sectionLink(page, name);

test("розділи: список 431 px завширшки, рядок 57 px, назва Inter 500 25,3 px, номер «01»…«06»", async ({ page }) => {
  await openSection(page, "Мови пошуку");
  near((await box(sectionIndex(page))).width, 431);
  for (const [at, name] of SECTION_NAMES.entries()) {
    const row = index(page, name);
    near((await box(row)).height, 57.2, 2);
    const style = await css(row, ["font-family", "font-weight", "font-size"]);
    expect(style["font-family"], name).toMatch(/^"?Inter/);
    expect(style["font-weight"], name).toBe("500");
    near(px(style["font-size"]), 25.3);
    await expect(row.locator("small"), name).toHaveText(`0${String(at + 1)}`);
  }
});

test("розділи: поточний білий, решта #93919d", async ({ page }) => {
  await openSection(page, "Розклад перевірок");
  expect((await css(index(page, "Розклад перевірок"), ["color"]))["color"]).toBe(WHITE);
  for (const name of SECTION_NAMES.filter((one) => one !== "Розклад перевірок")) expect((await css(index(page, name), ["color"]))["color"], name).toBe(GREY);
});

test("вміст: без картки й рамки, угорі «01 / 06», заголовок Manrope 700 54,7 px, пояснення 16,6 px #b3b1bc", async ({ page }) => {
  await openSection(page, "Мови пошуку");
  const body = await shown(page, "Мови пошуку");
  const card = await css(body, ["background-color", "border-top-width", "border-right-width", "border-bottom-width", "border-left-width", "box-shadow", "backdrop-filter"]);
  expect(alpha(card["background-color"])).toBe(0);
  for (const side of ["top", "right", "bottom", "left"]) expect(card[`border-${side}-width`], side).toBe("0px");
  expect(card["box-shadow"]).toBe("none");
  expect(card["backdrop-filter"]).toBe("none");
  const counter = body.getByText("01 / 06", { exact: true });
  const title = body.getByRole("heading", { level: 2, name: "Мови пошуку", exact: true });
  expect((await box(counter)).y).toBeLessThan((await box(title)).y);
  const heading = await css(title, ["font-family", "font-weight", "font-size"]);
  expect(heading["font-family"]).toMatch(/^"?Manrope/);
  expect(heading["font-weight"]).toBe("700");
  near(px(heading["font-size"]), 54.7);
  const lead = await css(body.locator("h2 + p"), ["font-size", "color"]);
  near(px(lead["font-size"]), 16.6);
  expect(lead["color"]).toBe(LEAD);
});

test("мова: рядок 65 px із лінією знизу — ручка, номер, назва 20,7 px, код, три клавіші", async ({ page }) => {
  await openSection(page, "Мови пошуку", { patch: { languages: ["uk", "ru", "en"] } });
  const row = languageList(page).getByRole("listitem").nth(1);
  const shape = await box(row);
  near(shape.height, 65);
  const line = await css(row, ["border-bottom-width", "border-bottom-color"]);
  expect(line["border-bottom-width"]).toBe("1px");
  near(alpha(line["border-bottom-color"]), 0.1, 0.02);
  const handle = row.locator("svg").first();
  const number = row.getByText("02", { exact: true });
  const name = row.getByText("Російська", { exact: true });
  const code = row.getByText("RU", { exact: true });
  const keys = row.getByRole("button");
  await expect(keys).toHaveCount(3);
  await expect(row).toHaveAttribute("draggable", "true");
  const style = await css(name, ["font-family", "font-weight", "font-size"]);
  expect(style["font-family"]).toMatch(/^"?Inter/);
  expect(style["font-weight"]).toBe("500");
  near(px(style["font-size"]), 20.7);
  const lefts = [handle, number, name, code, keys.nth(0), keys.nth(1), keys.nth(2)];
  let before = -1;
  for (const part of lefts) {
    const at = (await box(part)).x;
    expect(at).toBeGreaterThan(before);
    before = at;
  }
});

test("мінімальна якість: три клавіші 720p, 1080p, 4K замість випадного списку", async ({ page }) => {
  await openSection(page, "Якість відтворення", { patch: { min_quality: "1080p" } });
  const group = page.getByRole("group", { name: "Мінімальна якість", exact: true });
  await expect(group.getByRole("button")).toHaveText(["720p", "1080p", "4K"]);
  await expect(group.getByRole("button", { name: "1080p", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(group.getByRole("button", { name: "4K", exact: true })).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByRole("combobox", { name: "Мінімальна якість" })).toHaveCount(0);
  await group.getByRole("button", { name: "4K", exact: true }).click();
  await expect(group.getByRole("button", { name: "4K", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(group.getByRole("button", { name: "1080p", exact: true })).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByText("Є незбережені зміни", { exact: true })).toBeVisible();
});

test("мови пошуку: системних списків нема, нову мову шукають у полі за назвою чи кодом", async ({ page }) => {
  await openSection(page, "Мови пошуку");
  const body = await shown(page, "Мови пошуку");
  await expect(body.locator("select")).toHaveCount(0);
  await body.getByRole("button", { name: "Додати мову", exact: true }).click();
  await expect(body.getByRole("searchbox", { name: "Назва або код мови" })).toBeVisible();
});

test("екранки: назва 20,7 px, пояснення ліворуч, перемикач праворуч", async ({ page }) => {
  await openSection(page, "Якість відтворення");
  const toggle = page.getByRole("switch", { name: "Показувати екранки", exact: true });
  const body = await shown(page, "Якість відтворення");
  const title = body.getByText("Показувати екранки", { exact: true });
  near(px((await css(title, ["font-size"]))["font-size"]), 20.7);
  await expect(toggle).toHaveAccessibleDescription(/\S/);
  expect((await box(toggle)).x).toBeGreaterThan((await box(title)).x + (await box(title)).width);
  const area = await box(body);
  near((await box(toggle)).x + (await box(toggle)).width, area.x + area.width, 8);
});

test("«Зберегти й повернутися» і «Скасувати зміни» видно без прокручування, коли є зміни", async ({ page }) => {
  const many = Array.from({ length: 30 }, (_, at) => `Трекер ${String(at + 1)}`);
  await openSection(page, "Трекери", { trackers: many });
  await page.getByRole("switch", { name: "Трекер 1", exact: true }).click();
  await expect(saveButton(page)).toBeInViewport({ ratio: 1 });
  await expect(page.getByRole("button", { name: "Скасувати зміни", exact: true })).toBeInViewport({ ratio: 1 });
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
});
