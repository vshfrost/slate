import type { Page } from "@playwright/test";

import { stopClock } from "./support/page";
import { expectOffset, mockWaitlist, offsetOf, toWaitlist } from "./support/return";
import { advised, GB, row, searchView } from "./support/search";
import { bodies, expect, mockGet, mockSend, test } from "./support/test";
import { fourK, fullHd, line, openVersions, press, READY, recommended, SEARCH, series, sheet, SPEED_OK, withVersions } from "./support/versions";

// Екран версій: сезон, порожні стани, підвал і повернення (SL-251, «Стани й повернення»).

const seasonGroup = (page: Page) => sheet(page).getByRole("group", { name: "Сезон" });

test.describe("перемикання сезону", () => {
  const two = series({ versions: [fourK], recommendation: advised(1, "stream", SPEED_OK) });


  test("повернення до сезону, результат якого вже готовий, нового пошуку не запускає", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "def" } });
    await mockGet(page, "/board/searches/def", { json: { ...two, id: "def", season: 3 } });
    await openVersions(page, two);
    await press(seasonGroup(page).getByRole("button", { name: "Наступний сезон" }));
    await expect(page).toHaveURL("/search/def");
    await expect(seasonGroup(page).getByText("Сезон 3", { exact: true })).toBeVisible();
    await press(seasonGroup(page).getByRole("button", { name: "Попередній сезон" }));
    await expect(page).toHaveURL("/search/abc");
    await expect(seasonGroup(page).getByText("Сезон 2", { exact: true })).toBeVisible();
    expect(sent).toHaveLength(1);
  });

  test("сезон, що ще шукали й не дочекались, береться заново: готового результату нема", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "def" } });
    await mockGet(page, "/board/searches/def", { json: { ...two, id: "def", season: 3, status: "checking", checked: 1, total: 4, recommendation: null } });
    await openVersions(page, two);
    await press(seasonGroup(page).getByRole("button", { name: "Наступний сезон" }));
    await expect(sheet(page).getByText("Перевірено 1 з 4")).toBeVisible();
    await press(seasonGroup(page).getByRole("button", { name: "Попередній сезон" }));
    await expect(page).toHaveURL("/search/abc");
    await press(seasonGroup(page).getByRole("button", { name: "Наступний сезон" }));
    await expect.poll(() => sent.length).toBe(2);
  });
});

test.describe("нічого не знайдено", () => {
  const empty = searchView({ versions: [], recommendation: null, message: "Доступних версій поки немає." });

  test("«Шукати за текстом» шле лише текст запиту", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "def" } });
    await mockGet(page, "/board/searches/def", { json: { ...empty, id: "def" } });
    await openVersions(page, empty);
    await expect(sheet(page).getByText("Доступних версій поки немає.", { exact: true })).toBeVisible();
    await press(sheet(page).getByRole("button", { name: "Шукати за текстом" }));
    await expect(page).toHaveURL("/search/def");
    expect(bodies(sent)).toEqual([{ query: "Дюна" }]);
  });


  test("«Якість відтворення ↗» веде в налаштування якості", async ({ page }) => {
    await openVersions(page, empty);
    await expect(sheet(page).getByRole("link", { name: "Якість відтворення" }).first()).toHaveAttribute("href", "/settings/quality");
  });

  test("«Увімкнути автопошук» відкриває вікно автопошуку", async ({ page }) => {
    await mockGet(page, `${SEARCH}/wait`, { json: { status: "chosen", work: { tmdb_id: 1, kind: "movie", title: "Дюна: Частина друга", year: 2024 }, season: null } });
    const sent = await mockSend(page, "POST", `${SEARCH}/wait`, { json: { status: "added" } });
    await openVersions(page, empty);
    await press(sheet(page).getByRole("button", { name: "Увімкнути автопошук" }));
    await expect(page.getByText("Додано в лист очікування")).toBeVisible();
    expect(bodies(sent)).toEqual([{ tmdb_id: 1, kind: "movie" }]);
  });

});

test.describe("підвал", () => {
  test("«Чекаєш на іншу версію?», «Додати до автопошуку», «Якість відтворення ↗» і «Мови пошуку ↗»", async ({ page }) => {
    await openVersions(page);
    await expect(sheet(page).getByText("Чекаєш на іншу версію?", { exact: true })).toBeVisible();
    await expect(sheet(page).getByRole("button", { name: "Додати до автопошуку" })).toBeVisible();
    await expect(sheet(page).getByRole("link", { name: "Якість відтворення" })).toHaveAttribute("href", "/settings/quality");
    await expect(sheet(page).getByRole("link", { name: "Мови пошуку" })).toHaveAttribute("href", "/settings/languages");
  });

  test("«Додати до автопошуку» відкриває те саме вікно, що й раніше", async ({ page }) => {
    await mockGet(page, `${SEARCH}/wait`, { json: { status: "confirm", work: { tmdb_id: 1, kind: "movie", title: "Дюна: Частина друга", year: 2024 }, season: null } });
    await openVersions(page, { ...READY, chosen: false, tmdb_id: null, kind: null });
    await press(sheet(page).getByRole("button", { name: "Додати до автопошуку" }));
    await expect(page.getByText("Це той фільм?")).toBeVisible();
  });

  test("посилання підвалу не сині й зі стрілкою ↗", async ({ page }) => {
    await openVersions(page);
    const link = sheet(page).getByRole("link", { name: "Мови пошуку" });
    await expect(link).toBeVisible();
    const color = await link.evaluate((node) => getComputedStyle(node).color);
    expect(color).not.toBe("rgb(0, 0, 238)");
    await expect(link.locator("svg")).toHaveCount(1);
  });
});

test.describe("пошук за текстом і сумнівний збіг", () => {
  const doubtful = row(1, "1080p", "WEB-DL", { action: "stream", title: "Dune.1984.1080p.WEB-DL" });

  test("пошук за текстом попереджає, що тайтл не вибрано; збіг показує свою назву", async ({ page }) => {
    await openVersions(page, withVersions([doubtful], advised(1, "stream", SPEED_OK), { chosen: false, tmdb_id: null, kind: null }));
    await expect(sheet(page).getByText("Пошук за текстом: перевір, що це потрібний твір", { exact: true })).toBeVisible();
    await expect(recommended(page).getByText("Сумнівний збіг: Dune.1984.1080p.WEB-DL", { exact: true })).toBeVisible();
  });

});

test.describe("перехід в автопошук і назад", () => {
  test.use({ viewport: { width: 1024, height: 600 } });

  // Сім версій фільму: рекомендована й шість інших, щоб видача була довшою за екран.
  const many = Array.from({ length: 7 }, (_, index) => row(index + 1, `1080p №${String(index + 1)}`, "Toloka", { action: "stream", languages: ["uk"] }));
  const long = withVersions(many, advised(1, "stream", SPEED_OK));

  async function openLong(page: Page, view = long): Promise<void> {
    await stopClock(page);
    await mockWaitlist(page);
    await openVersions(page, view);
  }

  const specsButton = (page: Page, name: string) => line(page, name).getByRole("button", { name: "Технічні характеристики" });

  test("розкриті характеристики й «Інші версії», прокрутка — на місці (±2 px)", async ({ page }) => {
    await openLong(page);
    await press(page.getByRole("button", { name: /^Інші версії/ }));
    await press(specsButton(page, "1080p №5 · Toloka"));
    await expect(specsButton(page, "1080p №5 · Toloka")).toHaveAttribute("aria-expanded", "true");
    const panel = sheet(page).locator(".sheet-panel");
    await panel.evaluate((node) => { node.scrollTop = 250; });
    const place = await offsetOf(panel);
    expect(place).toBe(250);
    await toWaitlist(page);
    await page.goBack();
    await expect(page.getByRole("button", { name: /^Інші версії/ })).toHaveAttribute("aria-expanded", "true");
    await expect(specsButton(page, "1080p №5 · Toloka")).toHaveAttribute("aria-expanded", "true");
    await expect(specsButton(page, "1080p №4 · Toloka")).toHaveAttribute("aria-expanded", "false");
    await expectOffset(sheet(page).locator(".sheet-panel"), place);
  });

  test("розкриті характеристики рекомендованої теж пам’ятаються", async ({ page }) => {
    await openLong(page);
    await press(recommended(page).getByRole("button", { name: "Технічні характеристики" }));
    await toWaitlist(page);
    await page.goBack();
    await expect(recommended(page).getByRole("button", { name: "Технічні характеристики" })).toHaveAttribute("aria-expanded", "true");
  });


  test("повернення нічого не шле, окрім читання", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/1`, { status: 202, json: { status: "adding" } });
    await openLong(page);
    await toWaitlist(page);
    await page.goBack();
    await expect(recommended(page)).toBeVisible();
    expect(sent).toHaveLength(0);
  });
});

test.describe("розміри екрана", () => {
  const SIZES = [
    { width: 834, height: 1194 },
    { width: 1194, height: 834 },
    { width: 1440, height: 900 },
    { width: 2560, height: 1440 },
  ];
  const long = series({
    versions: Array.from({ length: 8 }, (_, index) =>
      row(index + 1, "4K Dolby Vision", `WEB-DL-${String(index)}`, { languages: ["uk", "en"], title: `Dune.Part.Two.2160p.${"GROUP".repeat(10)}`, episodes: { have: 6, total: 10, source: "files" } })),
    recommendation: advised(1, "download", "Краще спершу завантажити, близько 5 год."),
  });

  for (const size of SIZES) {
    test(`${String(size.width)}×${String(size.height)}: без горизонтального прокручування, головна кнопка видна`, async ({ page }) => {
      await page.setViewportSize(size);
      await openVersions(page, { ...long, space_left: 500 * GB });
      const wide = await page.evaluate(() => {
        const dialog = document.querySelector<HTMLElement>('[role="dialog"]');
        const inner = document.querySelector<HTMLElement>(".sheet-panel");
        return {
          page: document.documentElement.scrollWidth - document.documentElement.clientWidth,
          dialog: (dialog?.scrollWidth ?? 0) - (dialog?.clientWidth ?? 0),
          panel: (inner?.scrollWidth ?? 0) - (inner?.clientWidth ?? 0),
        };
      });
      expect(wide).toEqual({ page: 0, dialog: 0, panel: 0 });
      await expect(recommended(page).getByRole("button", { name: /Завантажити сезон 2/ })).toBeInViewport();
    });
  }
});

test("Tab доходить до головної кнопки, фокус видно, Enter додає", async ({ page }) => {
  const sent = await mockSend(page, "POST", `${SEARCH}/rows/1`, { status: 202, json: { status: "adding" } });
  await openVersions(page);
  let found = false;
  for (let step = 0; step < 14 && !found; step += 1) {
    await page.keyboard.press("Tab");
    found = (await page.evaluate(() => document.activeElement?.textContent ?? "")) === "Додати до колекції";
  }
  expect(found).toBe(true);
  const outline = await page.locator(":focus").evaluate((node) => ({ style: getComputedStyle(node).outlineStyle, width: parseFloat(getComputedStyle(node).outlineWidth) }));
  expect(outline.style).not.toBe("none");
  expect(outline.width).toBeGreaterThanOrEqual(2);
  await page.keyboard.press("Enter");
  await expect.poll(() => bodies(sent)).toEqual([{ action: "stream", confirmed: false }]);
});

test("кожна кнопка екрана має назву", async ({ page }) => {
  await openVersions(page, series({ versions: [fourK, fullHd], recommendation: advised(1, "stream", SPEED_OK) }));
  await press(page.getByRole("button", { name: /^Інші версії/ }));
  const names = await sheet(page).getByRole("button").evaluateAll((nodes) => nodes.map((node) => node.getAttribute("aria-label") ?? node.textContent.trim()));
  expect(names.filter((name) => name === "")).toEqual([]);
  expect(names).toEqual(expect.arrayContaining(["Закрити", "Попередній сезон", "Наступний сезон", "Додати сезон 2 до колекції", "Технічні характеристики", "Додати до автопошуку"]));
});
