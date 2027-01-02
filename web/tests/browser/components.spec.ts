import type { Page } from "@playwright/test";

import { mockAccount } from "./support/account";
import { spyWrites } from "./support/page";
import { GB, openBoard } from "./support/search";
import { expect, mockSend, test } from "./support/test";
import { cardOf, full, openTitle } from "./support/title";
import { entry, openWaitlist } from "./support/waitlist";
import { dropOnPage, mockTorrent, readFile, torrentFile } from "./support/torrent";
import { item, mockWall, wallLinks } from "./support/wall";

// Спільні елементи (src/ui) там, де їх бачить людина: клавіатура, підписи й назви для читача екрана.

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });

test.describe("кнопка", () => {
  test("у формі за замовчуванням type=button і форму не надсилає", async ({ page }) => {
    const sent = await spyWrites(page);
    await openTitle(page, cardOf({ note: { text: "перша", revision: 2 } }));
    await page.getByRole("textbox", { name: "Спільна нотатка" }).fill("друга");
    const erase = button(page, "Стерти");
    await expect(erase).toHaveAttribute("type", "button");
    await erase.click();
    await expect(page.getByRole("dialog", { name: "Стерти спільну нотатку?" })).toBeVisible();
    expect(await sent()).toEqual([]);
  });

  test("Enter і пробіл натискають кнопку", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    const dialog = page.getByRole("dialog", { name: "Початок", exact: true });
    for (const key of ["Enter", "Space"]) {
      await page.getByRole("list", { name: "Постери" }).getByRole("button", { name: "Початок" }).focus();
      await page.keyboard.press(key);
      await expect(dialog).toBeVisible();
      await dialog.getByRole("button", { name: "Закрити" }).click();
      await expect(dialog).toHaveCount(0);
    }
  });

  test("вимкнена кнопка не натискається", async ({ page }) => {
    await openTitle(page, cardOf());
    const erase = button(page, "Стерти");
    await expect(erase).toBeDisabled();
    await erase.click({ force: true });
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });
});

test.describe("поле", () => {
  test("підпис пов'язаний з полем: клік по підпису ставить у нього курсор", async ({ page }) => {
    await mockTorrent(page, {});
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const dialog = await readFile(page);
    await dialog.getByRole("button", { name: "Інший тайтл" }).click();
    const field = dialog.getByRole("textbox", { name: "Назва твору" });
    await field.blur();
    await expect(field).not.toBeFocused();
    await dialog.getByText("Назва твору", { exact: true }).click();
    await expect(field).toBeFocused();
    await page.keyboard.type("Початок");
    await expect(field).toHaveValue("Початок");
  });

  test("помилка читається разом з полем і оголошується", async ({ page }) => {
    const message = "Напиши, що шукати";
    await mockSend(page, "POST", "/board/searches", { status: 422, json: { code: "invalid_value", message } });
    await openBoard(page);
    await page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Пошук", exact: true }).click();
    const field = page.getByRole("textbox", { name: "Що шукати" });
    await field.fill("Дюна");
    await field.press("Enter");
    await expect(field).toHaveAttribute("aria-invalid", "true");
    await expect(field).toHaveAccessibleDescription(message);
    await expect(page.getByRole("alert")).toHaveText(message);
  });
});

test.describe("вкладки", () => {
  const tab = (page: Page, name: string) => page.getByRole("tab", { name });
  const panel = (page: Page, name: string) => page.getByRole("tabpanel", { name });

  test("перша вкладка вибрана, видно лише її панель", async ({ page }) => {
    await openTitle(page, cardOf());
    await expect(tab(page, "Нотатка")).toHaveAttribute("aria-selected", "true");
    await expect(panel(page, "Нотатка").getByRole("textbox", { name: "Спільна нотатка" })).toBeVisible();
    await expect(page.getByText("Трекер", { exact: true })).toHaveCount(0);
  });

  test("стрілка праворуч переходить на наступну й показує її панель", async ({ page }) => {
    await openTitle(page, cardOf());
    await tab(page, "Нотатка").focus();
    await page.keyboard.press("ArrowRight");
    await expect(tab(page, "Файл")).toBeFocused();
    await expect(tab(page, "Файл")).toHaveAttribute("aria-selected", "true");
    await expect(panel(page, "Файл").getByText("Якість", { exact: true })).toBeVisible();
  });

  test("стрілка ліворуч з першої йде на останню, Home і End — на краї", async ({ page }) => {
    await openTitle(page, cardOf());
    await tab(page, "Нотатка").focus();
    await page.keyboard.press("ArrowLeft");
    await expect(tab(page, "Історія")).toBeFocused();
    await page.keyboard.press("Home");
    await expect(tab(page, "Нотатка")).toBeFocused();
    await page.keyboard.press("End");
    await expect(tab(page, "Історія")).toBeFocused();
  });

  test("Tab з вкладок іде в панель, а не на сусідню вкладку", async ({ page }) => {
    await openTitle(page, cardOf());
    await tab(page, "Нотатка").focus();
    await expect(tab(page, "Файл")).toHaveAttribute("tabindex", "-1");
    await page.keyboard.press("Tab");
    await expect(panel(page, "Нотатка")).toBeFocused();
    // Назад — на вибрану вкладку, а не на останню в ряду.
    await page.keyboard.press("Shift+Tab");
    await expect(tab(page, "Нотатка")).toBeFocused();
  });
});

test.describe("значок, смуга прогресу й заглушка", () => {
  test("скачується → відсоток у написі стану, а на постері його показує смуга", async ({ page }) => {
    await mockWall(page, [item(1, { downloading: 42 })]);
    await page.goto("/");
    await expect(wallLinks(page).getByText("Завантажено 42%", { exact: true })).toBeVisible();
    await expect(wallLinks(page).locator(".wall-meter-fill")).toHaveCSS("width", /^\d/);
  });

  test("смуга прогресу має назву, значення й межі", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [full({ download: { percent: 37, speed: 0, eta: null, remux: null, problem: null } })] }));
    const bar = page.getByRole("progressbar", { name: "Скачування" });
    await expect(bar).toHaveAttribute("aria-valuenow", "37");
    await expect(bar).toHaveAttribute("aria-valuemin", "0");
    await expect(bar).toHaveAttribute("aria-valuemax", "100");
  });

  test("значення понад 100 обрізається", async ({ page }) => {
    await mockAccount(page, { disk: { used_bytes: 98 * GB, limit_bytes: 70 * GB, free_bytes: 500 * GB, available_bytes: 0 } });
    await page.goto("/settings/status");
    await expect(page.getByRole("progressbar", { name: "Місце, зайняте slate" })).toHaveAttribute("aria-valuenow", "100");
  });

  test("«Без постера» — свій файл борди з назвою, окремого тексту нема", async ({ page }) => {
    await mockWall(page, [item(1, { title: "Дюна", poster: null })]);
    await page.goto("/");
    const image = page.getByRole("img", { name: "Дюна" });
    await expect(image).toBeVisible();
    await expect(image).toHaveAttribute("src", /^(?!https?:).+/);
    await expect(page.getByText("Без постера")).toHaveCount(0);
  });
});
