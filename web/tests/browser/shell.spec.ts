import type { Page } from "@playwright/test";

import { expect, mockGet, test, type Reply } from "./support/test";
import { mockWall } from "./support/wall";

const MENU = [
  ["link", "Колекція"],
  ["link", "Пошук"],
  ["link", "Автопошук"],
  ["button", "Сповіщення"],
  ["link", "Налаштування"],
] as const;

const NOT_FOUND: Reply = { status: 404, json: { code: "not_found" } };

// Адреса, її заголовок і те, що вона просить в API.
const ADDRESSES: [string, string, (page: Page) => Promise<unknown>][] = [
  ["/", "Колекція", (page) => mockWall(page, [])],
  ["/title/7", "Тайтл", (page) => mockGet(page, "/board/titles/7", NOT_FOUND)],
  ["/search/abc", "Пошук у мережі", (page) => mockGet(page, "/board/searches/abc", NOT_FOUND)],
  ["/wait", "Лист очікування", (page) => mockGet(page, "/board/waitlist", { json: { items: [] } })],
  ["/settings/status", "Кабінет", (page) => mockGet(page, "/board/account", NOT_FOUND)],
  ["/add", "Додати роздачу", () => Promise.resolve()],
];

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const heading = (page: Page, name: string) => page.getByRole("heading", { level: 1, name, exact: true });

for (const [path, title, mock] of ADDRESSES) {
  test(`${path} відкривається напряму на своєму розділі, видно п’ять пунктів меню`, async ({ page }) => {
    await mock(page);
    await page.goto(path);
    await expect(heading(page, title)).toBeVisible();
    await expect(page).toHaveURL(path);
    for (const [role, name] of MENU) {
      // У налаштуваннях шестерня — кнопка «крок назад», а не посилання.
      const at = path.startsWith("/settings/") && name === "Налаштування" ? "button" : role;
      await expect(menu(page).getByRole(at, { name, exact: true })).toBeVisible();
    }
  });
}

test("невідома адреса → «Сторінку не знайдено» і посилання на борду", async ({ page }) => {
  await page.goto("/nothing/here");
  await expect(page.getByText("Сторінку не знайдено")).toBeVisible();
  await expect(page.getByRole("link", { name: "На борду" })).toHaveAttribute("href", "/");
});

test("Tab проходить пункти по порядку: колекція, пошук, автопошук, сповіщення, налаштування", async ({ page }) => {
  await mockWall(page, []);
  await page.goto("/");
  await expect(heading(page, "Колекція")).toBeVisible();
  for (const [role, name] of MENU) {
    await page.keyboard.press("Tab");
    await expect(menu(page).getByRole(role, { name, exact: true })).toBeFocused();
  }
});

test("Enter на шестерні «Налаштування» відкриває налаштування", async ({ page }) => {
  await mockWall(page, []);
  await mockGet(page, "/board/account", NOT_FOUND);
  await page.goto("/");
  await menu(page).getByRole("link", { name: "Налаштування" }).press("Enter");
  await expect(heading(page, "Кабінет")).toBeVisible();
  await expect(page).toHaveURL("/settings/languages");
});

test("«Пошук» відкриває вікно з назвою, «Закрити» ховає його", async ({ page }) => {
  await mockWall(page, []);
  await page.goto("/");
  await menu(page).getByRole("link", { name: "Пошук", exact: true }).click();
  const dialog = page.getByRole("region", { name: "Пошук" });
  await dialog.getByRole("button", { name: "Закрити" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page).toHaveURL("/");
});

test("«Назад» після переходу з борди в лист очікування повертає на борду", async ({ page }) => {
  await mockWall(page, []);
  await mockGet(page, "/board/waitlist", { json: { items: [] } });
  await page.goto("/");
  await menu(page).getByRole("link", { name: "Автопошук" }).click();
  await expect(heading(page, "Лист очікування")).toBeVisible();
  await page.goBack();
  await expect(heading(page, "Колекція")).toBeVisible();
  await expect(page).toHaveURL("/");
});
