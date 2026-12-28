import type { Locator, Page } from "@playwright/test";

import { expect, test } from "./support/test";
import { cardOf, full, openTitle } from "./support/title";

const streamed = () => cardOf({ releases: [full({ streaming: true })] });

type Box = { x: number; y: number; width: number; height: number };
const box = async (target: Locator): Promise<Box> => {
  const found = await target.boundingBox();
  if (found === null) throw new Error("елемента не видно");
  return found;
};
const near = (actual: number, wanted: number, tolerance = 2) => {
  expect(Math.abs(actual - wanted)).toBeLessThanOrEqual(tolerance);
};

const main = (page: Page) => page.locator(".title-card .title-main");
const lower = (page: Page) => page.locator(".title-card .title-tabs");
const css = (target: Locator, property: string) => target.evaluate((node, name) => getComputedStyle(node).getPropertyValue(name), property);
const story = (page: Page) => page.getByText("Юний Пол Атрід їде на пустельну планету Арракіс.", { exact: true });
const kind = (page: Page) => page.getByText("Фільм", { exact: true });
const actions = (page: Page) => ({
  play: page.getByRole("link", { name: "Відтворити" }),
  other: page.getByRole("button", { name: "Інша роздача" }),
  bin: page.getByRole("button", { name: "Видалити роздачу" }),
});

test.describe("картка: дві панелі праворуч від постера (1440×900)", () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openTitle(page, streamed());
  });

  test("верхня панель 832×590, нижня 832×295, проміжок 5 px, праворуч від постера", async ({ page }) => {
    const poster = await box(page.locator(".title-card .title-poster"));
    const top = await box(main(page));
    const bottom = await box(lower(page));
    near(top.width, 832);
    near(top.height, 590);
    near(bottom.width, 832);
    near(bottom.height, 295);
    near(top.x, poster.x + poster.width + 5);
    near(bottom.x, top.x);
    near(bottom.y, top.y + top.height + 5);
  });

  test("панелі мають тло #242428 і радіус 16 px", async ({ page }) => {
    for (const panel of [main(page), lower(page)]) {
      expect(await css(panel, "background-color")).toBe("rgb(36, 36, 40)");
      expect(await css(panel, "border-radius")).toBe("16px");
    }
  });

  test("назва → Manrope 700, 54,9 px", async ({ page }) => {
    const heading = page.getByRole("heading", { level: 1, name: "Дюна" });
    expect(await css(heading, "font-family")).toContain("Manrope");
    expect(await css(heading, "font-weight")).toBe("700");
    near(parseFloat(await css(heading, "font-size")), 54.9, 1);
  });

  test("опис → Inter 20,4 px, колір #ceced2", async ({ page }) => {
    expect(await css(story(page), "font-family")).toContain("Inter");
    near(parseFloat(await css(story(page), "font-size")), 20.4, 1);
    expect(await css(story(page), "color")).toBe("rgb(206, 206, 210)");
  });

  test("тип і стан → один рядок 11 px #c6a6ff", async ({ page }) => {
    expect(await css(kind(page), "font-size")).toBe("11px");
    expect(await css(kind(page), "color")).toBe("rgb(198, 166, 255)");
    const state = await box(page.getByRole("img", { name: "Доступно" }));
    const label = await box(kind(page));
    near(state.y + state.height / 2, label.y + label.height / 2, 4);
  });

  test("рік, жанр і тривалість → другий рядок #98989f під типом", async ({ page }) => {
    const first = await box(kind(page));
    for (const text of ["2021", "Science Fiction, Adventure", "2 год 35 хв"]) {
      const item = page.getByText(text, { exact: true });
      expect(await css(item, "color")).toBe("rgb(152, 152, 159)");
      expect((await box(item)).y).toBeGreaterThan(first.y + first.height - 1);
    }
    const year = await box(page.getByText("2021", { exact: true }));
    const runtime = await box(page.getByText("2 год 35 хв", { exact: true }));
    near(year.y, runtime.y, 3);
  });

  test("«TMDB» і «esc» → клавіші 52×52 угорі праворуч панелі, під меню", async ({ page }) => {
    const panel = await box(main(page));
    const menu = await box(page.locator(".menu"));
    const tmdb = await box(page.getByRole("link", { name: "TMDB" }));
    const esc = await box(page.getByRole("button", { name: "Закрити" }));
    for (const key of [tmdb, esc]) {
      near(key.width, 52);
      near(key.height, 52);
      expect(key.y).toBeGreaterThanOrEqual(menu.y + menu.height);
      expect(key.y).toBeLessThan(panel.y + 120);
      expect(key.x + key.width).toBeLessThanOrEqual(panel.x + panel.width);
    }
    expect(tmdb.x + tmdb.width).toBeLessThanOrEqual(esc.x);
    near(esc.x + esc.width, panel.x + panel.width - 15, 15);
  });

  test("«Відтворити» й «Інша роздача» → внизу верхньої панелі ліворуч, кошик → там само праворуч", async ({ page }) => {
    const panel = await box(main(page));
    const play = await box(actions(page).play);
    const other = await box(actions(page).other);
    const bin = await box(actions(page).bin);
    for (const key of [play, other, bin]) {
      expect(key.y + key.height).toBeGreaterThan(panel.y + panel.height - 48);
      expect(key.y + key.height).toBeLessThanOrEqual(panel.y + panel.height);
    }
    expect(play.x).toBeLessThan(panel.x + 60);
    expect(other.x).toBeGreaterThanOrEqual(play.x + play.width);
    expect(bin.x).toBeGreaterThan(panel.x + panel.width - 120);
    near(bin.y, play.y, 2);
  });

  test("над діями → рядок активної версії: якість, джерело, розмір", async ({ page }) => {
    const row = page.getByRole("group", { name: "Активна версія" });
    await expect(row).toContainText("2160p");
    await expect(row).toContainText("Toloka");
    await expect(row).toContainText(/58[\s,.]*\d* ?ГБ/);
    const version = await box(row);
    const play = await box(actions(page).play);
    expect(version.y + version.height).toBeLessThanOrEqual(play.y);
    expect(play.y - (version.y + version.height)).toBeLessThan(40);
  });
});
