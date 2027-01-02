import type { Locator, Page } from "@playwright/test";

import { expect, test } from "./support/test";
import { openBoard } from "./support/search";
import { openCabinet, openSettings } from "./support/account";
import { cardOf, openTitle } from "./support/title";
import { dropOnPage, mockTorrent, readFile, torrentFile } from "./support/torrent";
import { builder, entry, openBuilder } from "./support/waitlist";

// Кнопки, поля, перемикач, вибір, вкладки й вікна як у макеті (docs/web-board): обчислені стилі при 1440×900, допуск ±2 px.

test.use({ viewport: { width: 1440, height: 900 } });

const style = (node: Locator, props: string[]): Promise<Record<string, string>> =>
  node.evaluate((element, names) => {
    const computed = getComputedStyle(element);
    return Object.fromEntries(names.map((name) => [name, computed.getPropertyValue(name)]));
  }, props);

// «rgba(r, g, b, a)» → [r, g, b, a]
const channels = (value: string): number[] => (/rgba?\(([^)]+)\)/.exec(value)?.[1] ?? "").split(",").map((part) => Number(part.trim()));
const near = (value: string, expected: number[]): void => {
  const got = channels(value);
  expect(got.length, value).toBeGreaterThanOrEqual(3);
  for (const [at, want] of expected.slice(0, 3).entries()) expect(Math.abs((got[at] ?? -99) - want), value).toBeLessThanOrEqual(2);
  expect(Math.abs((got[3] ?? 1) - (expected[3] ?? 1)), value).toBeLessThanOrEqual(0.03);
};
const within = (value: number | undefined, expected: number, tolerance = 2): void => {
  expect(Math.abs((value ?? -999) - expected)).toBeLessThanOrEqual(tolerance);
};
const px = (value: string): number => Number.parseFloat(value);

const menuKey = (page: Page) => page.getByRole("navigation", { name: "Меню" }).locator("a, button").first();
const erase = (page: Page) => page.getByRole("button", { name: "Стерти", exact: true });
// Посилання з'являється, коли сервер відповів, що тайтл готовий до відтворення; до цього «Відтворити» — інший елемент.
const play = (page: Page) => page.getByRole("link", { name: "Відтворити", exact: true });
const tab = (page: Page, name: string) => page.getByRole("tab", { name, exact: true });
const resolutions = (page: Page) => builder(page).getByRole("group", { name: "Роздільність", exact: true });

const SELECTED_BG = [88, 32, 185, 0.65];
const SELECTED_BORDER = [204, 173, 255, 0.47];

test.describe("кнопка", () => {
  test("звичайна — скляна клавіша 52 px, радіус 23% висоти, відступи 8×17, скло й тіні меню", async ({ page }) => {
    await openTitle(page, cardOf());
    const props = ["height", "border-top-left-radius", "padding-top", "padding-left", "backdrop-filter", "box-shadow", "background-color"];
    const key = await style(erase(page), props);
    const reference = await style(menuKey(page), props);
    within(px(key["height"] ?? ""), 52);
    within(px(key["border-top-left-radius"] ?? ""), 52 * 0.23, 1);
    expect(px(key["padding-top"] ?? "")).toBe(8);
    expect(px(key["padding-left"] ?? "")).toBe(17);
    expect(key["backdrop-filter"]).toBe(reference["backdrop-filter"]);
    expect(key["box-shadow"]).toBe(reference["box-shadow"]);
    expect(key["background-color"]).toBe(reference["background-color"]);
  });

  test("головна дія — та сама клавіша з фіолетовим склом #602bbb ≈61%, межа #b08bf3 ≈50%, без градієнта", async ({ page }) => {
    await openTitle(page, cardOf({ available: true }));
    await expect(play(page)).toBeVisible();
    const main = await style(play(page), ["border-top-left-radius", "background-color", "border-top-color", "background-image", "backdrop-filter"]);
    within((await play(page).boundingBox())?.height, 52);
    within(px(main["border-top-left-radius"] ?? ""), 52 * 0.23, 1);
    near(main["background-color"] ?? "", [96, 43, 187, 0.61]);
    near(main["border-top-color"] ?? "", [176, 139, 243, 0.5]);
    expect(main["background-image"]).not.toContain("rgb(122, 56, 224)");
    expect(main["backdrop-filter"]).toContain("blur(16px)");
  });

  test("овальних кнопок нема: жодна кнопка сторінки не має радіуса 9999 px", async ({ page }) => {
    await openTitle(page, cardOf({ available: true }));
    // Відповідь `/play` замінює кнопку посиланням; замінений вузол уже не має стилів, і радіус читався б як NaN.
    await expect(page.getByRole("link", { name: "Відтворити" })).toBeVisible();
    const radii = await page.locator(".btn").evaluateAll((nodes) => nodes.map((node) => getComputedStyle(node).borderTopLeftRadius));
    expect(radii.length).toBeGreaterThan(0);
    for (const radius of radii) expect(px(radius)).toBeLessThan(20);
  });
});

test.describe("вибраний варіант і вкладка", () => {
  test("поточна вкладка — тло #5820b9a6, межа #ccadff78, а інші — звичайні клавіші", async ({ page }) => {
    await openTitle(page, cardOf());
    const current = await style(tab(page, "Нотатка"), ["background-color", "border-top-color", "height"]);
    near(current["background-color"] ?? "", SELECTED_BG);
    near(current["border-top-color"] ?? "", SELECTED_BORDER);
    within(px(current["height"] ?? ""), 52);
    const other = await style(tab(page, "Файл"), ["background-color", "border-top-color", "height"]);
    expect(other["background-color"]).not.toBe(current["background-color"]);
    expect(other["border-top-color"]).not.toBe(current["border-top-color"]);
    within(px(other["height"] ?? ""), 52);
  });

  test("вкладки — клавіші, а не підкреслений текст", async ({ page }) => {
    await openTitle(page, cardOf());
    const list = await style(page.getByRole("tablist"), ["border-bottom-width"]);
    expect(px(list["border-bottom-width"] ?? "")).toBe(0);
    for (const name of ["Нотатка", "Файл", "Історія"]) {
      const key = await style(tab(page, name), ["border-top-left-radius", "border-bottom-width", "backdrop-filter"]);
      within(px(key["border-top-left-radius"] ?? ""), 52 * 0.23, 1);
      expect(px(key["border-bottom-width"] ?? ""), name).toBe(1);
      expect(key["backdrop-filter"], name).toContain("blur(16px)");
    }
  });

  test("стрілки, Home і End переходять по вкладках-клавішах", async ({ page }) => {
    await openTitle(page, cardOf());
    await tab(page, "Нотатка").focus();
    await page.keyboard.press("ArrowRight");
    await expect(tab(page, "Файл")).toBeFocused();
    await expect(tab(page, "Файл")).toHaveCSS("background-color", "rgba(88, 32, 185, 0.65)");
    await page.keyboard.press("End");
    await expect(tab(page, "Історія")).toBeFocused();
    await page.keyboard.press("Home");
    await expect(tab(page, "Нотатка")).toBeFocused();
  });

  test("вибір із кількох варіантів — клавіші: натиснуте видно кольором і чути як aria-pressed", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await expect(resolutions(page).getByRole("checkbox")).toHaveCount(0);
    const on = resolutions(page).getByRole("button", { name: "1080p", exact: true });
    const off = resolutions(page).getByRole("button", { name: "720p", exact: true });
    await expect(on).toHaveAttribute("aria-pressed", "true");
    await expect(off).toHaveAttribute("aria-pressed", "false");
    const pressed = await style(on, ["background-color", "border-top-color", "height", "border-top-left-radius"]);
    near(pressed["background-color"] ?? "", SELECTED_BG);
    near(pressed["border-top-color"] ?? "", SELECTED_BORDER);
    // Клавіші умов тайтла — 47 px (макет), а не 52 px, як решта клавіш.
    within(px(pressed["height"] ?? ""), 47);
    expect((await style(off, ["background-color"]))["background-color"]).not.toBe(pressed["background-color"]);
    await off.click();
    await expect(off).toHaveAttribute("aria-pressed", "true");
    await expect(off).toHaveCSS("background-color", "rgba(88, 32, 185, 0.65)");
  });
});

test.describe("закриття", () => {
  test("картка: клавіша 52×52 з «esc» праворуч під меню, назва для скрінрідера «Закрити»", async ({ page }) => {
    await openTitle(page, cardOf());
    const close = page.getByRole("button", { name: "Закрити", exact: true });
    await expect(close).toContainText("esc");
    const box = await close.boundingBox();
    within(box?.width, 52);
    within(box?.height, 52);
    within(box?.x, 1368);
    within(box?.y, 80);
    expect(await style(close, ["backdrop-filter"])).toEqual(await style(menuKey(page), ["backdrop-filter"]));
  });

  test("вікно: клавіша 52×52 з «esc», назва «Закрити»", async ({ page }) => {
    await openBuilder(page, [entry()]);
    const close = builder(page).getByRole("button", { name: "Закрити", exact: true });
    await expect(close).toContainText("esc");
    const box = await close.boundingBox();
    within(box?.width, 52);
    within(box?.height, 52);
  });

  test("esc та інші kbd — Inter 15 px, 500, моноширинного шрифту на сторінці нема", async ({ page }) => {
    await openTitle(page, cardOf());
    const esc = await style(page.locator("kbd", { hasText: "esc" }), ["font-family", "font-size", "font-weight"]);
    expect(esc["font-family"]).toMatch(/^"?Inter"?,/);
    expect(esc["font-size"]).toBe("15px");
    expect(esc["font-weight"]).toBe("500");
    const families = await page.evaluate(() => [...document.querySelectorAll("*")].map((node) => getComputedStyle(node).fontFamily));
    for (const family of families) expect(family).not.toMatch(/mono|courier/i);
  });
});

test.describe("перемикач", () => {
  // Повзунок лишився в налаштуваннях; в умовах тайтла автододавання — клавіша (waitlist-screen.spec.ts).
  const screeners = (page: Page) => page.getByRole("switch", { name: "Показувати екранки" });

  test("повзунок 56×32 зі склом, ціль для дотику від 44 px, роль switch лишається", async ({ page }) => {
    await openCabinet(page);
    await openSettings(page, "Якість відтворення");
    const toggle = screeners(page);
    await expect(toggle).not.toBeChecked();
    const box = await toggle.boundingBox();
    within(box?.width, 56);
    within(box?.height, 32);
    const look = await style(toggle, ["appearance", "backdrop-filter", "border-top-left-radius"]);
    expect(look["appearance"]).toBe("none");
    expect(look["backdrop-filter"]).toContain("blur(16px)");
    const label = toggle.locator("xpath=ancestor::label[1]");
    await expect.poll(async () => (await label.boundingBox())?.height ?? 0).toBeGreaterThanOrEqual(44);
    await toggle.click();
    await expect(toggle).toBeChecked();
    await toggle.press("Space");
    await expect(toggle).not.toBeChecked();
  });

  test("увімкнений повзунок фіолетовий, як вибрана клавіша", async ({ page }) => {
    await openCabinet(page);
    await openSettings(page, "Якість відтворення");
    const toggle = screeners(page);
    await expect(toggle).not.toHaveCSS("background-color", "rgba(88, 32, 185, 0.65)");
    await toggle.click();
    await expect(toggle).toHaveCSS("background-color", "rgba(88, 32, 185, 0.65)");
  });

  test("автододавання в умовах тайтла — клавіша 47 px з роллю switch, увімкнена фіолетова", async ({ page }) => {
    await openBuilder(page, [entry()]);
    const key = builder(page).getByRole("switch", { name: "Автододавання" });
    await expect(key).toHaveCSS("background-color", "rgba(88, 32, 185, 0.65)");
    within((await key.boundingBox())?.height, 47);
    await key.click();
    await expect(key).not.toHaveCSS("background-color", "rgba(88, 32, 185, 0.65)");
    await key.press("Space");
    await expect(key).toBeChecked();
  });
});

test.describe("поле", () => {
  test("поле — скляна клавіша: від 52 px, радіус 23%, скло меню", async ({ page }) => {
    await mockTorrent(page, {});
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const dialog = await readFile(page);
    await dialog.getByRole("button", { name: "Інший тайтл" }).click();
    const field = dialog.getByRole("textbox", { name: "Назва твору", exact: true });
    const look = await style(field, ["height", "border-top-left-radius", "backdrop-filter", "font-size", "font-weight"]);
    within(px(look["height"] ?? ""), 52);
    within(px(look["border-top-left-radius"] ?? ""), 52 * 0.23, 1);
    expect(look["backdrop-filter"]).toBe((await style(menuKey(page), ["backdrop-filter"]))["backdrop-filter"]);
    expect(look["font-size"]).toBe("16px");
    expect(look["font-weight"]).toBe("500");
  });
});

test.describe("світла тема системи", () => {
  test("вікна лишаються темними, кольори ті самі, що в темній", async ({ page }) => {
    await page.emulateMedia({ colorScheme: "dark" });
    await openBuilder(page, [entry()]);
    const props = ["color", "background-image", "background-color", "box-shadow"];
    const dark = await style(builder(page), props);
    const save = builder(page).getByRole("button", { name: "Зберегти", exact: true });
    const darkSave = await style(save, ["color", "background-color", "border-top-color"]);
    await page.emulateMedia({ colorScheme: "light" });
    expect(await style(builder(page), props)).toEqual(dark);
    expect(await style(save, ["color", "background-color", "border-top-color"])).toEqual(darkSave);
    near(dark["color"] ?? "", [242, 242, 244, 1]);
  });
});

// Захист: це виконувалось і до змін, але нові клавіші, поля й вікна мають його зберегти.
const SIZES = [
  [834, 1194],
  [1194, 834],
  [1440, 900],
  [2560, 1440],
] as const;

test.describe("розміри екрана", () => {
  for (const [width, height] of SIZES) {
    test(`${String(width)}×${String(height)}: без горизонтального прокручування, текст на клавішах не обрізано`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await openBuilder(page, [entry()]);
      const scan = () => page.evaluate(() => ({
        overflow: document.documentElement.scrollWidth > window.innerWidth,
        clipped: [...document.querySelectorAll<HTMLElement>(".btn, .field, .switch-label")]
          .filter((node) => node.scrollWidth > node.clientWidth + 1 || node.scrollHeight > node.clientHeight + 1)
          .map((node) => node.textContent),
      }));
      expect(await scan()).toEqual({ overflow: false, clipped: [] });
      await builder(page).getByRole("button", { name: "Закрити", exact: true }).click();
      await openTitle(page, cardOf());
      expect(await scan()).toEqual({ overflow: false, clipped: [] });
    });
  }
});

test.describe("доступність клавіш", () => {
  test("кнопки, вкладки й перемикач — не менше 44×44 px", async ({ page }) => {
    await openBuilder(page, [entry()]);
    // Вікно ще з'являється (масштаб 0,98 → 1): міряємо, коли анімація скінчилась.
    await expect.poll(() => builder(page).locator("button, [role=tab], .switch-label").evaluateAll((nodes) =>
      nodes.map((node) => ({ name: node.textContent, box: node.getBoundingClientRect() }))
        .filter(({ box }) => box.width > 0 && (box.width < 43.9 || box.height < 43.9))
        .map(({ name }) => name))).toEqual([]);
  });

  test("фокус з клавіатури видно: контур 2 px", async ({ page }) => {
    await openTitle(page, cardOf());
    await page.keyboard.press("Tab");
    const outline = await page.evaluate(() => {
      const focused = document.activeElement;
      return focused === null ? "" : `${getComputedStyle(focused).outlineStyle} ${getComputedStyle(focused).outlineWidth}`;
    });
    expect(outline).toBe("solid 2px");
  });
});
