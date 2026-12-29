import type { Locator, Page } from "@playwright/test";

import { openBoard, GB } from "./support/search";
import { expect, mockSend, test } from "./support/test";
import { addScreen, dropOnPage, mockTorrent, pickFile, torrentFile } from "./support/torrent";

// Екран «Додати роздачу» як у макеті (docs/web-board, «Додавання .torrent»): вибір файлу, читання й замір, результат, помилки.
// Числа — обчислені стилі при 1440×900, допуск ±2 px.

test.use({ viewport: { width: 1440, height: 900 } });

const WHY = "швидкість роздачі 96 Мбіт/с, для перегляду потрібно 32 Мбіт/с";
const READY = { stage: "ready", advice: "🟢 стрім", measured_mbps: 96, bitrate_mbps: 32, why: WHY } as const;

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
  await expect(node).toBeVisible();
  const found = await node.boundingBox();
  if (found === null) throw new Error("елемента не видно");
  return found;
};
const plus = (page: Page) => page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Додати роздачу" });
const button = (screen: Locator, name: string) => screen.getByRole("button", { name, exact: true });

// Екран з уже прочитаним файлом: результат на екрані.
async function result(page: Page, patch: Parameters<typeof mockTorrent>[1] = READY): Promise<Locator> {
  await mockTorrent(page, patch);
  await openBoard(page);
  await dropOnPage(page, torrentFile());
  const screen = addScreen(page);
  await expect(screen.locator("[data-panel]")).toBeVisible();
  return screen;
}

// Усі картки з рамкою з чотирьох боків (клавіші не рахуємо): екран їх мати не повинен.
const framed = (screen: Locator) =>
  screen.evaluate((root) =>
    [root, ...root.querySelectorAll("*")]
      .filter((node) => !node.matches("button, a, kbd, input"))
      .filter((node) => {
        const css = getComputedStyle(node);
        return [css.borderTopWidth, css.borderRightWidth, css.borderBottomWidth, css.borderLeftWidth].every((width) => Number.parseFloat(width) > 0);
      })
      .map((node) => node.tagName.toLowerCase()),
  );

test.describe("плюс у меню", () => {
  test("одразу відкриває вибір файлу; скасовано — лишається екран додавання", async ({ page }) => {
    await openBoard(page);
    const chooser = page.waitForEvent("filechooser", { timeout: 3000 });
    await plus(page).click();
    await expect(chooser).resolves.toBeDefined();
    await (await chooser).setFiles([]);
    await expect(page).toHaveURL(/\/add$/);
    await expect(button(addScreen(page), "Вибрати файл")).toBeVisible();
  });
});

test.describe("файлу нема", () => {
  test("посередині екрана клавіша-значок 90×90 з радіусом 24 px", async ({ page }) => {
    await openBoard(page);
    await plus(page).click();
    const symbol = addScreen(page).locator("[data-symbol]");
    const found = await box(symbol);
    within(found.width, 90);
    within(found.height, 90);
    within(px((await style(symbol, ["border-top-left-radius"]))["border-top-left-radius"]), 24, 1);
    within(found.x + found.width / 2, 720);
  });

  test("пояснення 20,4 px і «Вибрати файл» — по центру екрана", async ({ page }) => {
    await openBoard(page);
    await plus(page).click();
    const screen = addScreen(page);
    const text = screen.locator("[data-stage-text]");
    within(px((await style(text, ["font-size"]))["font-size"]), 20.4, 0.5);
    const start = await box(screen.locator("[data-symbol]"));
    const key = await box(button(screen, "Вибрати файл"));
    within(key.x + key.width / 2, 720);
    const middle = (start.y + key.y + key.height) / 2;
    within(middle, 450, 60);
  });
});

test.describe("читання й замір", () => {
  test("читання файлу — етап посередині, 20,4 px, хвилі рухаються", async ({ page }) => {
    await mockSend(page, "POST", "/torrent-files", () => new Promise<never>(() => undefined));
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const status = addScreen(page).getByRole("status");
    await expect(status).toHaveText("Читаємо файл…");
    within(px((await style(status, ["font-size"]))["font-size"]), 20.4, 0.5);
    const found = await box(status);
    within(found.x + found.width / 2, 720);
    const waves = addScreen(page).locator("[data-waves] path").first();
    await expect(waves).toBeAttached();
    expect((await style(waves, ["animation-name"]))["animation-name"]).not.toBe("none");
  });

  test("замір — поточний етап посередині, 20,4 px, хвилі рухаються", async ({ page }) => {
    await mockTorrent(page, { stage: "measuring" });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = addScreen(page);
    const current = screen.locator('[aria-current="step"]');
    await expect(current).toHaveText("Міряємо швидкість…");
    within(px((await style(current, ["font-size"]))["font-size"]), 20.4, 0.5);
    const found = await box(current);
    within(found.x + found.width / 2, 720);
    const waves = screen.locator("[data-waves] path").first();
    expect((await style(waves, ["animation-name"]))["animation-name"]).not.toBe("none");
    await expect(screen.locator("[data-panel]")).toHaveCount(0);
  });

  test("зі зменшенням руху хвилі стоять", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await mockTorrent(page, { stage: "measuring" });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const waves = addScreen(page).locator("[data-waves] path").first();
    await expect(waves).toBeAttached();
    await expect.poll(async () => (await style(waves, ["animation-name"]))["animation-name"]).toBe("none");
  });
});

test.describe("результат", () => {
  test("постер ліворуч 593 px завширшки, праворуч панель з радіусом 16 px", async ({ page }) => {
    const screen = await result(page);
    const poster = await box(screen.locator("[data-poster]"));
    within(poster.x, 5);
    within(poster.width, 593);
    const panel = screen.locator("[data-panel]");
    const found = await box(panel);
    within(found.x, 603);
    within(px((await style(panel, ["border-top-left-radius"]))["border-top-left-radius"]), 16, 1);
  });

  test("назва — Manrope 700, 54,7 px; поруч «Інший тайтл»", async ({ page }) => {
    const screen = await result(page);
    const title = screen.getByRole("heading", { level: 2, name: "Початок (2010)", exact: true });
    const css = await style(title, ["font-family", "font-weight", "font-size"]);
    expect(css["font-family"]).toContain("Manrope");
    expect(css["font-weight"]).toBe("700");
    within(px(css["font-size"]), 54.7);
    const name = await box(title);
    const other = await box(button(screen, "Інший тайтл"));
    expect(other.y).toBeGreaterThanOrEqual(name.y);
    expect(other.y).toBeLessThan(name.y + name.height + 100);
  });

  test("місце, швидкість і потрібна швидкість — рядки 17,9 px, значення праворуч; під ними смуга 5 px", async ({ page }) => {
    const screen = await result(page);
    const metrics = screen.locator("[data-metrics]");
    const rail = await box(metrics.locator("[data-rail]"));
    within(rail.height, 5, 1);
    for (const label of ["Місце на диску", "Швидкість", "Для перегляду потрібно"]) {
      const name = metrics.locator(`dt:text-is('${label}')`);
      within(px((await style(name, ["font-size"]))["font-size"]), 17.9, 0.5);
      const value = metrics.locator(`dt:text-is('${label}') + dd`);
      const left = await box(name);
      const right = await box(value);
      expect(right.x).toBeGreaterThan(left.x + left.width);
      within(right.x + right.width, rail.x + rail.width);
      expect(right.y + right.height).toBeLessThanOrEqual(rail.y + 1);
    }
  });

  test("порада — Manrope 700, 31,7 px, причина 20,4 px", async ({ page }) => {
    const screen = await result(page);
    const advice = screen.getByRole("heading", { level: 3, name: "Радимо стрімити", exact: true });
    const css = await style(advice, ["font-family", "font-weight", "font-size"]);
    expect(css["font-family"]).toContain("Manrope");
    expect(css["font-weight"]).toBe("700");
    within(px(css["font-size"]), 31.7);
    within(px((await style(screen.getByText(WHY, { exact: true }), ["font-size"]))["font-size"]), 20.4, 0.5);
  });

  test("«Стрімити», «Скачати», «Виріши за мене» — в один ряд під причиною, рекомендований виділено", async ({ page }) => {
    const screen = await result(page);
    const reason = await box(screen.getByText(WHY, { exact: true }));
    const stream = await box(button(screen, "Стрімити"));
    const download = await box(button(screen, "Скачати"));
    const auto = await box(button(screen, "Виріши за мене"));
    within(stream.y, download.y, 1);
    within(stream.y, auto.y, 1);
    expect(download.x).toBeGreaterThan(stream.x + stream.width);
    expect(auto.x).toBeGreaterThan(download.x + download.width);
    expect(stream.y).toBeGreaterThanOrEqual(reason.y + reason.height);
    const [chosen, other] = await Promise.all([
      style(button(screen, "Стрімити"), ["background-color"]),
      style(button(screen, "Скачати"), ["background-color"]),
    ]);
    expect(chosen["background-color"]).not.toBe(other["background-color"]);
    await expect(button(screen, "Стрімити")).toHaveAttribute("data-recommended", "true");
  });
});

test.describe("помилки й особливі стани — на тому самому екрані, без карток із рамкою", () => {
  test("файл не .torrent", async ({ page }) => {
    await mockTorrent(page, {});
    await openBoard(page);
    await dropOnPage(page, torrentFile("Фільм.mkv"));
    const screen = addScreen(page);
    await expect(screen.getByRole("alert")).toBeVisible();
    const heading = await box(screen.getByRole("heading", { name: "Не вдалося відкрити" }));
    within(heading.x + heading.width / 2, 720);
    expect(await framed(screen)).toEqual([]);
    await expect(page).toHaveURL(/\/add$/);
  });

  test("дублікат", async ({ page }) => {
    const screen = await result(page, { owned: "✅ вже на стрімі", card: "abc-1" });
    await expect(screen.getByText("Уже додано")).toBeVisible();
    expect(await framed(screen)).toEqual([]);
    await expect(page).toHaveURL(/\/add$/);
  });

  test("брак місця", async ({ page }) => {
    const screen = await result(page, { ...READY, fits: false, size: 200 * GB, short: 50 * GB });
    await expect(screen.getByText("Бракує 50 ГБ")).toBeVisible();
    expect(await framed(screen)).toEqual([]);
    await expect(page).toHaveURL(/\/add$/);
  });

  test("без заміру", async ({ page }) => {
    const screen = await result(page, { stage: "unmeasured" });
    await expect(screen.getByText("Виміряти швидкість не вдалось. Поради нема — вибери сам.")).toBeVisible();
    expect(await framed(screen)).toEqual([]);
    await expect(page).toHaveURL(/\/add$/);
  });
});

test.describe("розміри, цілі, контраст, фокус", () => {
  const SIZES = [
    { width: 834, height: 1194 },
    { width: 1194, height: 834 },
    { width: 1440, height: 900 },
    { width: 2560, height: 1440 },
  ];
  const long = "Дуже.довга.назва.роздачі.без.пробілів.".repeat(6);

  for (const size of SIZES) {
    test(`${String(size.width)}×${String(size.height)}: без горизонтального прокручування, текст не обрізано`, async ({ page }) => {
      await page.setViewportSize(size);
      await openBoard(page);
      await plus(page).click();
      await expect(addScreen(page).locator("[data-symbol]")).toBeVisible();
      const fits = () =>
        page.evaluate(() => {
          const text = [...document.querySelectorAll("section[aria-labelledby] *")].filter((node) => {
            const rect = node.getBoundingClientRect();
            return rect.width > 0 && (rect.right > innerWidth + 1 || rect.left < -1);
          });
          return { page: document.documentElement.scrollWidth <= document.documentElement.clientWidth, outside: text.map((node) => node.tagName) };
        });
      expect(await fits()).toEqual({ page: true, outside: [] });
      await mockTorrent(page, { name: long, files: [{ path: `${long}.mkv`, size: 25 * GB }], ...READY, replaces: true });
      await pickFile(page);
      await expect(addScreen(page).locator("[data-panel]")).toBeVisible();
      expect(await fits()).toEqual({ page: true, outside: [] });
      for (const node of ["[data-poster]", "[data-panel]"]) {
        const found = await box(addScreen(page).locator(node));
        expect(found.x + found.width).toBeLessThanOrEqual(size.width + 1);
      }
    });
  }

  test("кнопки екрана не менші за 44×44", async ({ page }) => {
    const screen = await result(page);
    const small = await screen.locator("button, a[href]").evaluateAll((nodes) =>
      nodes
        .map((node) => ({ name: node.getAttribute("aria-label") ?? node.textContent, rect: node.getBoundingClientRect() }))
        .filter(({ rect }) => rect.width < 43.5 || rect.height < 43.5)
        .map(({ name }) => name),
    );
    expect(small).toEqual([]);
  });

  test("контраст тексту від 4.5:1", async ({ page }) => {
    const screen = await result(page);
    const lowest = await screen.evaluate((root) => {
      const parse = (value: string): number[] => (value.match(/[\d.]+/g) ?? []).map(Number);
      const light = (channels: number[]) => {
        const [r = 0, g = 0, b = 0] = channels.map((value) => {
          const unit = value / 255;
          return unit <= 0.03928 ? unit / 12.92 : ((unit + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
      };
      const backdrop = (node: Element): number[] => {
        let under = [25, 25, 28];
        const chain: Element[] = [];
        for (let at: Element | null = node; at !== null; at = at.parentElement) chain.unshift(at);
        for (const item of chain) {
          const [r = 0, g = 0, b = 0, a = 1] = parse(getComputedStyle(item).backgroundColor);
          if (a > 0) under = under.map((base, index) => a * (index === 0 ? r : index === 1 ? g : b) + (1 - a) * base);
        }
        return under;
      };
      let worst = 21;
      for (const node of root.querySelectorAll("h2, h3, p, small, dt, dd, summary, li")) {
        if (!node.textContent.trim() || node.closest("button")) continue;
        const a = light(parse(getComputedStyle(node).color).slice(0, 3));
        const b = light(backdrop(node));
        worst = Math.min(worst, (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05));
      }
      return worst;
    });
    expect(lowest).toBeGreaterThanOrEqual(4.5);
  });

  test("фокус видно на «Вибрати файл» і на діях результату", async ({ page }) => {
    await openBoard(page);
    await plus(page).click();
    const pick = button(addScreen(page), "Вибрати файл");
    await expect(addScreen(page).locator("[data-symbol]")).toBeVisible();
    const focused = async (target: Locator) => {
      await target.focus();
      await page.keyboard.press("Shift+Tab");
      await page.keyboard.press("Tab");
      const outline = await style(target, ["outline-style", "outline-width"]);
      expect(outline["outline-style"]).not.toBe("none");
      expect(px(outline["outline-width"])).toBeGreaterThanOrEqual(2);
    };
    await focused(pick);
    await mockTorrent(page, READY);
    await dropOnPage(page, torrentFile());
    const screen = addScreen(page);
    await expect(screen.locator("[data-panel]")).toBeVisible();
    for (const name of ["Інший тайтл", "Стрімити", "Скачати", "Виріши за мене"]) await focused(button(screen, name));
  });
});

