import type { Locator } from "@playwright/test";

import { alpha, box, css, LEAD, near, openSection, px, SECTION_NAMES, shown } from "./support/look";
import { expect, test } from "./support/test";

// Вигляд решти розділів налаштувань за макетом docs/web-board: «Якість відтворення», «Ліміти завантажень», «Розклад перевірок», «Трекери», «Сервіси».
// Список розділів, «Мови пошуку» й екранки — settings-look.spec.ts.

test.use({ viewport: { width: 1440, height: 900 } });

// Назви рядків і пояснень у макеті: 20,7 px і 16,6 px.
async function title(locator: Locator): Promise<void> {
  const style = await css(locator, ["font-size", "font-weight", "font-family"]);
  near(px(style["font-size"]), 20.7);
  expect(style["font-weight"]).toBe("500");
  expect(style["font-family"]).toMatch(/^"?Inter/);
}

// Те, що праворуч від назви: перемикач, поле чи список.
async function rightOf(name: Locator, control: Locator): Promise<void> {
  const left = await box(name);
  const right = await box(control);
  expect(right.x).toBeGreaterThanOrEqual(left.x + left.width - 1);
  near(right.y + right.height / 2, left.y + left.height / 2, 40);
}

for (const [at, section] of SECTION_NAMES.slice(1).entries()) {
  test(`${section}: розкладка розділу — «0${String(at + 2)} / 06», заголовок Manrope 700 54,7 px, пояснення 16,6 px, без картки`, async ({ page }) => {
    await openSection(page, section);
    const body = await shown(page, section);
    const card = await css(body, ["background-color", "border-top-width", "border-bottom-width", "box-shadow", "backdrop-filter"]);
    expect(alpha(card["background-color"])).toBe(0);
    expect(card["border-top-width"]).toBe("0px");
    expect(card["border-bottom-width"]).toBe("0px");
    expect(card["box-shadow"]).toBe("none");
    expect(card["backdrop-filter"]).toBe("none");
    const heading = body.getByRole("heading", { level: 2, name: section, exact: true });
    expect((await box(body.getByText(`0${String(at + 2)} / 06`, { exact: true }))).y).toBeLessThan((await box(heading)).y);
    const style = await css(heading, ["font-family", "font-weight", "font-size"]);
    expect(style["font-family"]).toMatch(/^"?Manrope/);
    expect(style["font-weight"]).toBe("700");
    near(px(style["font-size"]), 54.7);
    const lead = await css(body.locator("h2 + p"), ["font-size", "color"]);
    near(px(lead["font-size"]), 16.6);
    expect(lead["color"]).toBe(LEAD);
  });
}

test("розклад перевірок: «Часовий пояс» — назва 20,7 px, вибір праворуч; групи часів — заголовки 25,9 px", async ({ page }) => {
  await openSection(page, "Розклад перевірок");
  const body = await shown(page, "Розклад перевірок");
  const name = body.getByText("Часовий пояс", { exact: true });
  await title(name);
  await rightOf(name, body.getByRole("combobox", { name: "Часовий пояс" }));
  for (const group of ["Лист очікування", "Нові серії"]) {
    const head = body.getByRole("heading", { level: 3, name: group, exact: true });
    near(px((await css(head, ["font-size"]))["font-size"]), 25.9);
    expect((await css(head, ["font-family"]))["font-family"]).toMatch(/^"?Manrope/);
  }
});

test("трекери: назва 20,7 px і перемикач праворуч, рядки розділені лініями", async ({ page }) => {
  await openSection(page, "Трекери");
  const body = await shown(page, "Трекери");
  for (const name of ["Rutracker", "Toloka", "Кінохвиля"]) {
    const label = body.getByText(name, { exact: true });
    await title(label);
    await rightOf(label, body.getByRole("switch", { name, exact: true }));
  }
  const rows = body.getByRole("list", { name: "Трекери" }).getByRole("listitem");
  for (const row of await rows.all()) {
    const line = await css(row, ["border-bottom-width", "border-top-left-radius", "background-color"]);
    expect(line["border-bottom-width"]).toBe("1px");
    expect(line["border-top-left-radius"]).toBe("0px");
    expect(alpha(line["background-color"])).toBe(0);
  }
});

test("ліміти завантажень: «Ліміт скачувань, ГБ» — назва 20,7 px, поле праворуч", async ({ page }) => {
  await openSection(page, "Ліміти завантажень");
  const body = await shown(page, "Ліміти завантажень");
  const name = body.getByText("Ліміт скачувань, ГБ", { exact: true });
  await title(name);
  await rightOf(name, body.getByRole("textbox", { name: "Ліміт скачувань, ГБ" }));
});

test("якість відтворення: бітрейт, Dolby Vision, ремукс і перетворення — назва 20,7 px, пояснення, перемикач чи поле праворуч", async ({ page }) => {
  await openSection(page, "Якість відтворення");
  const body = await shown(page, "Якість відтворення");
  const bitrate = body.getByText("Найбільший бітрейт телевізора, Мбіт/с", { exact: true });
  await title(bitrate);
  await rightOf(bitrate, body.getByRole("textbox", { name: "Найбільший бітрейт телевізора, Мбіт/с" }));
  for (const name of ["Телевізор показує Dolby Vision", "Автоматичний ремукс після скачування", "Перетворювати Dolby Vision P7 на P8.1"]) {
    const label = body.getByText(name, { exact: true });
    await title(label);
    const toggle = body.getByRole("switch", { name, exact: true });
    await rightOf(label, toggle);
    await expect(toggle, name).toHaveAccessibleDescription(/\S/);
  }
});

test("сервіси: кожен сервіс — рядок із назвою 20,7 px, поясненням 16,6 px і лінією, без картки", async ({ page }) => {
  await openSection(page, "Сервіси");
  const body = await shown(page, "Сервіси");
  for (const name of ["Jellyfin", "TorrServer", "Prowlarr", "qBittorrent", "Telegram"]) {
    const head = body.getByRole("heading", { level: 3, name, exact: true });
    await title(head);
    const row = head.locator("xpath=ancestor::*[self::a or self::button or self::section or self::div][1]");
    const look = await css(row, ["background-color", "border-bottom-width", "border-top-left-radius", "box-shadow"]);
    expect(alpha(look["background-color"]), name).toBe(0);
    expect(look["border-top-left-radius"], name).toBe("0px");
    expect(look["box-shadow"], name).toBe("none");
  }
  const about = body.getByText("Дивитися фільми та серіали, вибирати озвучення й субтитри.", { exact: true });
  near(px((await css(about, ["font-size"]))["font-size"]), 16.6);
});
