import type { Page } from "@playwright/test";

import { openBoard, searchView } from "./support/search";
import { expect, mockGet, test } from "./support/test";
import { builder, entry, openBuilder } from "./support/waitlist";
import { mockWall } from "./support/wall";

// Скляне вікно (src/ui/Window.tsx) там, де його бачить людина: пошук із меню, пошук у мережі, лист очікування.

const SEARCH = "/board/searches/abc";

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const lens = (page: Page) => menu(page).getByRole("button", { name: "Пошук" });
const panel = (page: Page) => page.getByRole("dialog", { name: "Пошук", exact: true });

test.describe("вікно", () => {
  // Питання «Незбережені зміни» над конструктором умов: «Закрити» (у заголовку), «Залишитися» першою, «Зберегти» останньою.
  async function openQuestion(page: Page) {
    await openBuilder(page, [entry()]);
    await builder(page).getByRole("group", { name: "Роздільність", exact: true }).getByRole("button", { name: "720p", exact: true }).click();
    await builder(page).getByRole("button", { name: "Закрити", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "Незбережені зміни" });
    const control = (name: string) => dialog.getByRole("button", { name, exact: true });
    return { close: control("Закрити"), first: control("Залишитися"), last: control("Зберегти") };
  }

  test("має назву, заголовок і кнопку «Закрити»", async ({ page }) => {
    await openBoard(page);
    await lens(page).click();
    await expect(panel(page).getByRole("heading", { name: "Пошук" })).toBeVisible();
    await expect(panel(page).getByRole("button", { name: "Закрити" })).toBeVisible();
    await expect(panel(page).getByRole("textbox", { name: "Що шукати" })).toBeVisible();
  });

  test("Escape закриває вікно меню, і фокус повертається на кнопку", async ({ page }) => {
    await openBoard(page);
    await lens(page).focus();
    await page.keyboard.press("Enter");
    await expect(panel(page)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(lens(page)).toBeFocused();
  });

  test("після відкриття фокус на першому елементі вмісту", async ({ page }) => {
    const { first } = await openQuestion(page);
    await expect(first).toBeFocused();
  });

  test("у вікні без елементів у вмісті фокус на «Закрити»", async ({ page }) => {
    await mockGet(page, SEARCH, { status: 404, json: { code: "not_found" } });
    await page.goto("/search/abc");
    const dialog = page.getByRole("dialog", { name: "Пошук у мережі" });
    await expect(dialog.getByText("Пошук застарів або не знайдений. Повтори пошук.")).toBeVisible();
    await expect(dialog.getByRole("button", { name: "Закрити" })).toBeFocused();
  });

  test("Tab з останнього елемента вікна йде на перший, а не за вікно", async ({ page }) => {
    const { close, last } = await openQuestion(page);
    await last.focus();
    await page.keyboard.press("Tab");
    await expect(close).toBeFocused();
  });

  test("Shift+Tab з першого елемента вікна йде на останній", async ({ page }) => {
    const { close, last } = await openQuestion(page);
    await close.focus();
    await page.keyboard.press("Shift+Tab");
    await expect(last).toBeFocused();
  });
});

test.describe("два вікна одне над одним", () => {
  // Результати пошуку, а над ними «Додати до листа очікування», яке відкриває їхня кнопка.
  async function openStack(page: Page) {
    await mockWall(page, []);
    await mockGet(page, SEARCH, { json: searchView({ total: 0, checked: 0, message: "Нічого не знайдено." }) });
    const work = { tmdb_id: 1, kind: "movie", title: "Дюна: Частина друга", year: 2024 };
    await mockGet(page, `${SEARCH}/wait`, { json: { status: "confirm", work, season: null } });
    await page.goto("/search/abc");
    const results = page.getByRole("dialog", { name: "Дюна: Частина друга" });
    const opener = results.getByRole("button", { name: "Додати до листа очікування", exact: true });
    await opener.focus();
    await page.keyboard.press("Enter");
    const question = page.getByRole("dialog", { name: "Додати до листа очікування", exact: true });
    await expect(question.getByText("Це той фільм?")).toBeVisible();
    return { results, question, opener };
  }

  test("Escape закриває лише верхнє, наступний Escape — те, що під ним", async ({ page }) => {
    const { results, question } = await openStack(page);
    await page.keyboard.press("Escape");
    await expect(question).toHaveCount(0);
    await expect(results).toBeVisible();
    await expect(page).toHaveURL("/search/abc");
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL("/");
  });

  test("закрите верхнє вікно повертає фокус на кнопку, що його відкрила", async ({ page }) => {
    const { question, opener } = await openStack(page);
    await page.keyboard.press("Escape");
    await expect(question).toHaveCount(0);
    await expect(opener).toBeFocused();
  });
});

test.describe("меню: лічильник", () => {
  // Типова відповідь фікстури — без сповіщень. Лічильник із числом нових — у notices.spec.ts.
  test("нових сповіщень нема → лічильника нема, назва проста", async ({ page }) => {
    await openBoard(page);
    const bell = menu(page).getByRole("button", { name: "Сповіщення", exact: true });
    await expect(bell).toBeVisible();
    await expect(bell).not.toContainText(/\d/);
  });
});
