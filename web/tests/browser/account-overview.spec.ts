import type { Locator, Page } from "@playwright/test";

import type { Account } from "../../src/account/types";
import { enterSettings, mockAccount, openCabinet, sectionIndex, sectionLink, STATUSES, withStatus } from "./support/account";
import { expect, test } from "./support/test";

// Вигляд «Стану системи» за макетом docs/web-board (розділ «Кабінет»). Числа — обчислені стилі при 1440×900, допуск ±2 px.
// Поведінка огляду (стани сервісів, числа, шестерня) — account.spec.ts.

const GB = 1024 ** 3;
const SIZES = [
  { width: 834, height: 1194 },
  { width: 1194, height: 834 },
  { width: 1440, height: 900 },
  { width: 2560, height: 1440 },
];
const LILAC = "rgb(198, 166, 255)";
const LONG_ADVICE = "На сервері перевірте службу: systemctl status jellyfin, перезапустіть її й подивіться журнал: journalctl -u jellyfin --since today";

test.use({ viewport: { width: 1440, height: 900 } });

const main = (page: Page) => page.getByRole("main");
const tile = (page: Page, name: string) => main(page).getByRole("region", { name, exact: true });
const tiles = (page: Page) => main(page).getByRole("group", { name: "Сервіси", exact: true });
const space = (page: Page) => main(page).getByRole("region", { name: "Місце", exact: true });
const checks = (page: Page) => main(page).getByRole("region", { name: "Наступні перевірки", exact: true });
const waitlist = (page: Page) => checks(page).getByRole("button", { name: /Лист очікування/ });
const series = (page: Page) => checks(page).getByRole("button", { name: /Нові серії/ });

async function open(page: Page, patch: Partial<Account> = {}): Promise<void> {
  await openCabinet(page, { patch });
  await expect(tile(page, "Jellyfin")).toBeVisible();
}

const css = (locator: Locator, names: string[]): Promise<Record<string, string>> =>
  locator.evaluate((node, props) => {
    const style = getComputedStyle(node);
    return Object.fromEntries(props.map((name) => [name, style.getPropertyValue(name)]));
  }, names);

const px = (value: string | undefined): number => parseFloat(value ?? "NaN");

function near(actual: number, expected: number, tolerance = 2): void {
  expect(actual).toBeGreaterThanOrEqual(expected - tolerance);
  expect(actual).toBeLessThanOrEqual(expected + tolerance);
}

const alpha = (color: string | undefined): number => {
  const parts = /rgba?\(([^)]+)\)/.exec(color ?? "")?.[1]?.split(",").map((part) => parseFloat(part)) ?? [];
  return parts[3] ?? 1;
};

const box = async (locator: Locator) => {
  const found = await locator.boundingBox();
  if (found === null) throw new Error("елемента нема на сторінці");
  return found;
};

test("поля сторінки 82 px з боків, заголовок «Кабінет» — Manrope 700, 38,9 px", async ({ page }) => {
  await open(page);
  const title = main(page).getByRole("heading", { level: 1, name: "Кабінет", exact: true });
  await expect(title).toBeVisible();
  const style = await css(title, ["font-family", "font-weight", "font-size"]);
  expect(style["font-family"]).toMatch(/^"?Manrope/);
  expect(style["font-weight"]).toBe("700");
  near(px(style["font-size"]), 38.9);
  const client = await page.evaluate(() => document.documentElement.clientWidth);
  const group = await box(tiles(page));
  near(group.x, 82);
  near(client - (group.x + group.width), 82);
  near((await box(title)).x, 82);
});

test("сервіси — чотири клавіші в ряд, 96–128 px заввишки, радіус 18 px, назва Inter 18 px, значок світлий акцент", async ({ page }) => {
  await open(page);
  await expect(tiles(page)).toBeVisible();
  const boxes = [];
  for (const name of ["Jellyfin", "TorrServer", "Prowlarr", "qBittorrent"]) {
    const one = tile(page, name);
    boxes.push(await box(one));
    near(px((await css(one, ["border-top-left-radius"]))["border-top-left-radius"]), 18);
    const title = await css(one.getByRole("heading", { name, exact: true }), ["font-family", "font-size"]);
    expect(title["font-family"]).toMatch(/^"?Inter/);
    near(px(title["font-size"]), 18, 1);
    expect((await css(one.locator("svg").first(), ["color"]))["color"]).toBe(LILAC);
  }
  for (const one of boxes) {
    expect(one.y).toBe(boxes[0]?.y);
    expect(one.height).toBeGreaterThanOrEqual(96);
    expect(one.height).toBeLessThanOrEqual(128);
  }
  const lefts = boxes.map((one) => one.x);
  expect([...lefts].sort((a, b) => a - b)).toEqual(lefts);
  expect(new Set(lefts).size).toBe(4);
});

for (const size of SIZES) {
  test(`${String(size.width)}×${String(size.height)}: сервіс не працює → причина в його клавіші, висота ряду не ламається`, async ({ page }) => {
    await page.setViewportSize(size);
    await open(page, {
      statuses: withStatus("jellyfin", { state: "down", label: "не відповідає", advice: LONG_ADVICE }),
      problems: [{ service: "Jellyfin", text: "Jellyfin не відповів: час очікування вичерпано" }],
    });
    await expect(tile(page, "Jellyfin")).toContainText("не відповідає");
    await expect(tile(page, "Jellyfin")).toContainText(LONG_ADVICE);
    await expect(tile(page, "Jellyfin")).toContainText("Jellyfin не відповів: час очікування вичерпано");
    await expect(tile(page, "TorrServer")).not.toContainText("systemctl");
    for (const name of ["Jellyfin", "TorrServer", "Prowlarr", "qBittorrent"]) {
      const one = await box(tile(page, name));
      expect(one.height, name).toBeGreaterThanOrEqual(96);
      expect(one.height, name).toBeLessThanOrEqual(128);
    }
    // Увесь текст причини досяжний: клавіша не ріже його без прокрутки.
    const reachable = await tile(page, "Jellyfin").evaluate((node) => {
      const blocks = [...node.querySelectorAll<HTMLElement>("*")].filter((one) => one.scrollHeight > one.clientHeight + 1);
      return blocks.every((one) => getComputedStyle(one).overflowY === "auto" && one.tabIndex === 0);
    });
    expect(reachable).toBe(true);
  });
}

test("вільне місце — число Manrope 500, 135 px, поруч «ГБ» 62 px", async ({ page }) => {
  await open(page);
  const number = space(page).getByText("50", { exact: true });
  await expect(number).toBeVisible();
  const big = await css(number, ["font-family", "font-weight", "font-size"]);
  expect(big["font-family"]).toMatch(/^"?Manrope/);
  expect(big["font-weight"]).toBe("500");
  near(px(big["font-size"]), 135);
  const unit = space(page).getByText("ГБ", { exact: true });
  await expect(unit).toBeVisible();
  near(px((await css(unit, ["font-size"]))["font-size"]), 62);
  const [numberBox, unitBox] = [await box(number), await box(unit)];
  expect(unitBox.x).toBeGreaterThanOrEqual(numberBox.x + numberBox.width - 1);
  expect(unitBox.y + unitBox.height).toBeGreaterThanOrEqual(numberBox.y);
  expect(unitBox.y).toBeLessThan(numberBox.y + numberBox.height);
});

test("смуга місця — на всю ширину, 6 px, градієнт; під нею «Використано» ліворуч і «Ліміт» праворуч, 17,7 px", async ({ page }) => {
  await open(page);
  const bar = space(page).getByRole("progressbar", { name: "Місце, зайняте slate" });
  await expect(bar).toBeVisible();
  await expect(tiles(page)).toBeVisible();
  const full = await box(tiles(page));
  const track = await box(bar);
  near(track.height, 6, 0.5);
  near(track.width, full.width, 1);
  near(track.x, full.x, 1);
  const fill = await css(bar.locator("> *").first(), ["background-image"]);
  expect(fill["background-image"]).toMatch(/linear-gradient.*rgb\(107, 40, 213\).*rgb\(198, 166, 255\)/);
  const used = space(page).getByText("Використано 20 ГБ", { exact: true });
  const limit = space(page).getByText("Ліміт 70 ГБ", { exact: true });
  await expect(used).toBeVisible();
  await expect(limit).toBeVisible();
  const [usedBox, limitBox] = [await box(used), await box(limit)];
  near(usedBox.x, track.x, 1);
  near(limitBox.x + limitBox.width, track.x + track.width, 1);
  expect(usedBox.y).toBeGreaterThanOrEqual(track.y + track.height);
  near(usedBox.y, limitBox.y, 2);
  near(px((await css(used, ["font-size"]))["font-size"]), 17.7, 1);
  near(px((await css(limit, ["font-size"]))["font-size"]), 17.7, 1);
});

test("наступні перевірки листа й серіалів — дві колонки, час Manrope 500, 90 px, світлий акцент", async ({ page }) => {
  await open(page);
  await expect(waitlist(page)).toBeVisible();
  await expect(series(page)).toBeVisible();
  const [left, right] = [await box(waitlist(page)), await box(series(page))];
  near(left.y, right.y, 1);
  expect(right.x).toBeGreaterThan(left.x + left.width - 1);
  for (const [one, text] of [[waitlist(page), "09:00"], [series(page), "21:15"]] as const) {
    const time = one.getByText(text, { exact: true });
    await expect(time).toBeVisible();
    const style = await css(time, ["font-family", "font-weight", "font-size", "color"]);
    expect(style["font-family"]).toMatch(/^"?Manrope/);
    expect(style["font-weight"]).toBe("500");
    near(px(style["font-size"]), 90);
    expect(style["color"]).toBe(LILAC);
  }
  await expect(waitlist(page)).toContainText("29.03");
  await expect(series(page)).toContainText("29.03");
});

test("блоки розділено лініями #ffffff21 на всю ширину, карток із рамкою й тінню нема", async ({ page }) => {
  await open(page);
  await expect(tiles(page)).toBeVisible();
  const full = await box(tiles(page));
  const line = async (locator: Locator, side: "top" | "bottom") => {
    const style = await css(locator, [`border-${side}-width`, `border-${side}-style`, `border-${side}-color`]);
    expect(px(style[`border-${side}-width`])).toBeGreaterThanOrEqual(1);
    expect(style[`border-${side}-style`]).toBe("solid");
    near(alpha(style[`border-${side}-color`]), 0x21 / 255, 0.01);
    expect(style[`border-${side}-color`]).toMatch(/^rgba\(255, 255, 255,/);
    near((await box(locator)).width, full.width, 1);
  };
  await line(tiles(page), "bottom");
  await line(checks(page), "top");
  await line(checks(page), "bottom");
  for (const block of [space(page), checks(page), tiles(page)]) {
    const style = await css(block, ["box-shadow", "border-left-width", "border-right-width", "border-top-left-radius", "background-color", "background-image"]);
    expect(style["box-shadow"]).toBe("none");
    expect(px(style["border-left-width"])).toBe(0);
    expect(px(style["border-right-width"])).toBe(0);
    expect(px(style["border-top-left-radius"])).toBe(0);
    expect(alpha(style["background-color"])).toBe(0);
    expect(style["background-image"]).toBe("none");
  }
});

test("натиснуто місце → відкриваються «Ліміти завантажень»", async ({ page }) => {
  await open(page);
  await expect(space(page).getByRole("button")).toBeVisible();
  await space(page).getByRole("button").click();
  await expect(page.getByRole("heading", { level: 2, name: "Ліміти завантажень", exact: true })).toBeVisible();
  await expect(page).toHaveURL("/settings/limits");
});

test("натиснуто час листа чи серіалів → відкривається «Розклад перевірок»", async ({ page }) => {
  await open(page);
  await expect(waitlist(page)).toBeVisible();
  await waitlist(page).click();
  await expect(page.getByRole("heading", { level: 2, name: "Розклад перевірок", exact: true })).toBeVisible();
  await sectionLink(page, "Стан системи").click();
  await series(page).click();
  await expect(page.getByRole("heading", { level: 2, name: "Розклад перевірок", exact: true })).toBeVisible();
});

test("«Налаштування» у «Стані системи» відкриває «Мови пошуку», а не розділ, обраний раніше", async ({ page }) => {
  await open(page);
  await space(page).getByRole("button").click();
  await expect(page.getByRole("heading", { level: 2, name: "Ліміти завантажень", exact: true })).toBeVisible();
  await sectionLink(page, "Стан системи").click();
  await enterSettings(page).click();
  await expect(page.getByRole("heading", { level: 2, name: "Мови пошуку", exact: true })).toBeVisible();
});

test("«Налаштування» у «Стані системи» — посилання з заголовком у одному ряду, ціль від 44×44, ліворуч від краю сторінки", async ({ page }) => {
  await open(page);
  const link = enterSettings(page);
  const target = await box(link);
  expect(target.width).toBeGreaterThanOrEqual(44);
  expect(target.height).toBeGreaterThanOrEqual(44);
  const title = await box(main(page).getByRole("heading", { level: 2, name: "Стан системи", exact: true }));
  near(target.y + target.height / 2, title.y + title.height / 2, 40);
  expect(target.x).toBeGreaterThan(title.x + title.width);
  await link.focus();
  const outline = await css(link, ["outline-style", "outline-width"]);
  expect(outline["outline-style"]).not.toBe("none");
  expect(px(outline["outline-width"])).toBeGreaterThanOrEqual(2);
});

test("меню розділів налаштувань: «Стан системи» — посилання від 44×44", async ({ page }) => {
  await open(page);
  await enterSettings(page).click();
  await expect(sectionIndex(page)).toBeVisible();
  // Поки налаштування вантажаться, меню перемальовується: міряємо вже готове.
  await expect(page.getByText("Завантаження…")).toHaveCount(0);
  const status = await box(sectionLink(page, "Стан системи"));
  expect(status.width).toBeGreaterThanOrEqual(44);
  expect(status.height).toBeGreaterThanOrEqual(44);
});

test("вільне місце на диску менше за залишок ліміту → це видно", async ({ page }) => {
  await open(page, { disk: { used_bytes: 20 * GB, limit_bytes: 70 * GB, free_bytes: 30 * GB, available_bytes: 30 * GB } });
  const note = space(page).getByText("Вільно на диску 30 ГБ — менше за залишок ліміту 50 ГБ", { exact: true });
  await expect(note).toBeVisible();
  expect((await css(note, ["color"]))["color"]).toBe("rgb(239, 193, 135)");
  await expect(space(page).getByText("30", { exact: true })).toBeVisible();
});

test("вільного місця на диску вистачає або воно невідоме → про нестачу не пишемо", async ({ page }) => {
  await open(page);
  await expect(space(page).getByText("Вільно на диску 500 ГБ", { exact: true })).toBeVisible();
  await expect(space(page)).not.toContainText("менше за залишок");
  await mockAccount(page, { disk: { used_bytes: 20 * GB, limit_bytes: 70 * GB, free_bytes: 50 * GB, available_bytes: 50 * GB } });
  await page.reload();
  await expect(space(page).getByText("Вільно на диску 50 ГБ", { exact: true })).toBeVisible();
  await expect(space(page)).not.toContainText("менше за залишок");
});

for (const size of SIZES) {
  test(`${String(size.width)}×${String(size.height)}: огляд без горизонтального прокручування, текст не обрізано`, async ({ page }) => {
    await page.setViewportSize(size);
    await open(page, { statuses: withStatus("jellyfin", { state: "down", label: "не відповідає", advice: LONG_ADVICE }) });
    await expect(space(page).getByRole("progressbar")).toBeVisible();
    const report = await page.evaluate(() => {
      const root = document.documentElement;
      const cut: string[] = [];
      for (const node of document.querySelectorAll<HTMLElement>("main *")) {
        const style = getComputedStyle(node);
        const clips = style.overflowX !== "visible";
        if (clips && node.scrollWidth > node.clientWidth + 1 && node.textContent.trim() !== "") cut.push(`${node.tagName} ${node.textContent.slice(0, 30)}`);
        const own = [...node.childNodes].some((child) => child.nodeType === Node.TEXT_NODE && (child.textContent ?? "").trim() !== "");
        if (own) {
          const rect = node.getBoundingClientRect();
          if (rect.left < 0 || rect.right > root.clientWidth + 1) cut.push(`${node.tagName} за межами: ${node.textContent.slice(0, 30)}`);
        }
      }
      return { scroll: root.scrollWidth, client: root.clientWidth, cut };
    });
    expect(report.scroll).toBeLessThanOrEqual(report.client);
    expect(report.cut).toEqual([]);
  });
}

test("кнопки огляду не менші за 44×44, фокус видно", async ({ page }) => {
  await open(page);
  const buttons = main(page).getByRole("button");
  await expect(buttons).toHaveCount(3);
  for (const one of await buttons.all()) {
    const found = await box(one);
    expect(found.width).toBeGreaterThanOrEqual(44);
    expect(found.height).toBeGreaterThanOrEqual(44);
    await one.focus();
    const outline = await css(one, ["outline-style", "outline-width"]);
    expect(outline["outline-style"]).not.toBe("none");
    expect(px(outline["outline-width"])).toBeGreaterThanOrEqual(2);
  }
});

test("контраст тексту огляду від 4.5:1, і коли сервіс не працює", async ({ page }) => {
  await open(page, {
    statuses: STATUSES.map((status) => (status.id === "qbittorrent" ? { ...status, state: "down", label: "не відповідає", advice: "Перевірте qBittorrent" } : status)),
    disk: { used_bytes: 20 * GB, limit_bytes: 70 * GB, free_bytes: 30 * GB, available_bytes: 30 * GB },
  });
  await expect(space(page).getByText("менше за залишок", { exact: false })).toBeVisible();
  const low = await page.evaluate(() => {
    type Rgba = [number, number, number, number];
    const parse = (color: string): Rgba => {
      const parts = (/rgba?\(([^)]+)\)/.exec(color)?.[1] ?? "0,0,0,0").split(",").map((part) => parseFloat(part));
      return [parts[0] ?? 0, parts[1] ?? 0, parts[2] ?? 0, parts[3] ?? 1];
    };
    const over = (top: Rgba, bottom: Rgba): Rgba => {
      const a = top[3] + bottom[3] * (1 - top[3]);
      const mix = (i: 0 | 1 | 2) => (top[i] * top[3] + bottom[i] * bottom[3] * (1 - top[3])) / (a || 1);
      return [mix(0), mix(1), mix(2), a];
    };
    const light = (c: Rgba) => {
      const channel = (v: number) => (v / 255 <= 0.03928 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4);
      return 0.2126 * channel(c[0]) + 0.7152 * channel(c[1]) + 0.0722 * channel(c[2]);
    };
    const result: string[] = [];
    for (const node of document.querySelectorAll<HTMLElement>("main *")) {
      if (![...node.childNodes].some((child) => child.nodeType === Node.TEXT_NODE && (child.textContent ?? "").trim() !== "")) continue;
      let background: Rgba = [25, 25, 28, 1];
      const chain: HTMLElement[] = [];
      for (let up: HTMLElement | null = node; up !== null; up = up.parentElement) chain.unshift(up);
      for (const one of chain) background = over(parse(getComputedStyle(one).backgroundColor), background);
      const color = over(parse(getComputedStyle(node).color), background);
      const [bright, dark] = [Math.max(light(color), light(background)), Math.min(light(color), light(background))];
      const ratio = (bright + 0.05) / (dark + 0.05);
      if (ratio < 4.5) result.push(`${node.textContent.slice(0, 30)}: ${ratio.toFixed(2)}`);
    }
    return result;
  });
  expect(low).toEqual([]);
});
