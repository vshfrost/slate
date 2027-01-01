import type { Locator, Page } from "@playwright/test";

import { expect, mockGet, test } from "./support/test";
import { cardOf } from "./support/title";
import { item, items, mockWall, wallLinks } from "./support/wall";

// Новий вигляд колекції: заголовок із лічильником, підпис під постером і один напис про стан (docs/new-ui/collection.md).

type Box = { x: number; y: number; width: number; height: number };

async function box(locator: Locator): Promise<Box> {
  const found = await locator.boundingBox();
  if (found === null) throw new Error("Елемента нема на екрані");
  return found;
}

// Вказівник Chromium від початку в куті (0, 0), тобто на першій картці: відводимо його на меню.
async function awayFromWall(page: Page): Promise<void> {
  const menu = await box(page.getByRole("navigation", { name: "Меню" }));
  await page.mouse.move(menu.x + menu.width / 2, menu.y + menu.height - 1);
}

test.describe("заголовок і лічильник", () => {
  test("видно заголовок «Колекція» і кількість усіх тайтлів, а не лише підвантажених", async ({ page }) => {
    await mockWall(page, items(60));
    await page.goto("/");
    await expect(wallLinks(page)).toHaveCount(24);
    const heading = page.getByRole("heading", { level: 1, name: "Колекція", exact: true });
    await expect(heading).toBeVisible();
    await expect(page.getByText("60 тайтлів", { exact: true })).toBeVisible();
  });

  for (const [count, text] of [
    [1, "1 тайтл"],
    [3, "3 тайтли"],
    [11, "11 тайтлів"],
    [21, "21 тайтл"],
  ] as const) {
    test(`${String(count)} → «${text}»`, async ({ page }) => {
      await mockWall(page, items(count));
      await page.goto("/");
      await expect(wallLinks(page)).toHaveCount(count);
      await expect(page.getByText(text, { exact: true })).toBeVisible();
    });
  }

  test("заголовок під меню не лежить: нижче меню й над постерами", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockWall(page, items(8));
    await page.goto("/");
    const heading = await box(page.getByRole("heading", { level: 1, name: "Колекція", exact: true }));
    const first = await box(wallLinks(page).nth(0));
    expect(heading.y + heading.height).toBeLessThanOrEqual(first.y);
    expect(heading.x).toBeGreaterThanOrEqual(0);
  });
});

test.describe("порції й «Показати ще»", () => {
  test("є кнопка «Показати ще»: натиснули → ще 24, на останній порції кнопки нема", async ({ page }) => {
    // Низька сторінка: нижній край 24-ї порції далі за запас підвантаження, тож сама вона не довантажиться.
    await page.setViewportSize({ width: 1024, height: 600 });
    await mockWall(page, items(50));
    await page.goto("/");
    await expect(wallLinks(page)).toHaveCount(24);
    const more = page.getByRole("button", { name: "Показати ще", exact: true });
    await expect(more).toBeVisible();
    // Клік без прокрутки до кнопки: прокрутка наблизила б низ до краю, і наступну порцію підвантажила б вона, а не кнопка.
    await more.dispatchEvent("click");
    await expect(wallLinks(page)).toHaveCount(48);
    await page.getByRole("button", { name: "Показати ще", exact: true }).dispatchEvent("click");
    await expect(wallLinks(page)).toHaveCount(50);
    await expect(page.getByRole("button", { name: "Показати ще", exact: true })).toHaveCount(0);
  });
});

test.describe("назва, рік і тип", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  async function open(page: Page, ...patches: Parameters<typeof item>[1][]): Promise<void> {
    await mockWall(page, patches.map((patch, n) => item(n + 1, patch)));
    await page.goto("/");
    await expect(wallLinks(page)).toHaveCount(patches.length);
    await awayFromWall(page);
  }

  test("без наведення видно назву, рік і тип через крапку", async ({ page }) => {
    await open(page, { title: "Дюна", year: 2021, kind: "movie" }, { title: "Тед Лассо", year: 2020, kind: "tv" });
    const [film, series] = [wallLinks(page).nth(0), wallLinks(page).nth(1)];
    await expect(film.locator(".wall-title")).toHaveCSS("opacity", "1");
    await expect(film.locator(".wall-title")).toContainText("Дюна");
    await expect(film.locator(".wall-title")).toContainText("2021 · Фільм");
    await expect(series.locator(".wall-title")).toContainText("Тед Лассо");
    await expect(series.locator(".wall-title")).toContainText("2020 · Серіал");
  });

  test("року нема, тип є → лише тип", async ({ page }) => {
    await open(page, { title: "Дюна", year: null, kind: "movie" });
    await expect(wallLinks(page).nth(0).locator(".wall-title small")).toHaveText("Фільм");
  });

  test("підпис лежить над зоною стану", async ({ page }) => {
    await open(page, { title: "Дюна", year: 2021, kind: "movie", available: true, watched: true });
    const card = wallLinks(page).nth(0);
    const caption = await box(card.locator(".wall-title small"));
    const state = await box(card.locator(".wall-state"));
    expect(caption.y + caption.height).toBeLessThanOrEqual(state.y + 0.5);
    const frame = await box(card);
    expect(state.y + state.height).toBeLessThanOrEqual(frame.y + frame.height + 0.5);
  });
});

test.describe("напис про стан", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  for (const [what, patch, text] of [
    ["скачується", { available: true, downloading: 62 }, "Завантажено 62%"],
    ["помилка", { available: true, problem: { kind: "error", reason: "qBittorrent: помилка" } }, "Збій завантаження"],
    ["нові серії", { available: true, new_episodes: true }, "Нові серії"],
    ["ще не відкрито", { available: true, unopened: true }, "Нове"],
    ["переглянуто", { available: true, watched: true }, "Переглянуто"],
    ["нема роздачі", { available: false }, "Недоступно"],
  ] as const) {
    test(`${what} → «${text}» текстом, який читає і читач екрана`, async ({ page }) => {
      await mockWall(page, [item(1, { title: "Дюна", ...patch })]);
      await page.goto("/");
      const card = wallLinks(page).nth(0);
      const state = card.locator(".wall-state");
      await expect(state).toBeVisible();
      await expect(state).toHaveText(text);
      await expect(card).toHaveAccessibleName(new RegExp(text));
      await expect(card.getByRole("img")).toHaveCount(0);
    });
  }

  test("кілька станів разом → один напис, головний", async ({ page }) => {
    await mockWall(page, [
      item(1, { available: true, watched: true, unopened: true, new_episodes: true, downloading: 30, problem: { kind: "stalled", reason: "нема даних" } }),
      item(2, { available: true, watched: true, unopened: true, new_episodes: true, downloading: 30 }),
      item(3, { available: true, watched: true, unopened: true, new_episodes: true }),
      item(4, { available: true, watched: true, unopened: true }),
      item(5, { available: false, watched: true }),
    ]);
    await page.goto("/");
    const texts = ["Збій завантаження", "Завантажено 30%", "Нові серії", "Нове", "Переглянуто"];
    for (const [n, text] of texts.entries()) {
      const state = wallLinks(page).nth(n).locator(".wall-state");
      await expect(state).toHaveCount(1);
      await expect(state).toHaveText(text);
    }
  });

  test("напис стану видно без наведення й він не зникає, коли навести", async ({ page }) => {
    await mockWall(page, [item(1, { available: true, watched: true })]);
    await page.goto("/");
    await awayFromWall(page);
    const state = wallLinks(page).nth(0).locator(".wall-state");
    await expect(state).toHaveCSS("opacity", "1");
    await wallLinks(page).nth(0).hover();
    await expect(state).toHaveCSS("opacity", "1");
  });
});

test.describe("нове після відкриття", () => {
  test("«Нове» зникає після першого відкриття картки, тайтл лишається", async ({ page }) => {
    await mockWall(page, [item(1, { title: "Дюна", available: true, unopened: true })]);
    await mockGet(page, "/board/titles/w1", { json: cardOf({ id: "w1", title: "Дюна", available: false }) });
    await page.goto("/");
    const card = wallLinks(page);
    await expect(card.locator(".wall-state")).toHaveText("Нове");
    await card.click();
    await expect(page.getByRole("heading", { level: 1, name: "Дюна" })).toBeVisible();
    await page.getByRole("region", { name: "Картка тайтла" }).getByRole("button", { name: "Закрити" }).click();
    await expect(card).toBeVisible();
    await expect(card.locator(".wall-state")).toHaveCount(0);
  });
});
