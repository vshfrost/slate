import type { Page } from "@playwright/test";

import { enterSettings, openCabinet, openSettings, sectionIndex, sectionLink, SECTION_ADDRESSES, SETTINGS, settingsForm, STATUS_ADDRESS } from "./support/account";
import { box } from "./support/look";
import { expect, test } from "./support/test";
import { mockWall } from "./support/wall";

// Каркас налаштувань: розділи з власними адресами. Шестерня й повернення — settings-gear.spec.ts, збереження й вихід — settings-save.spec.ts.

const NAMES = SECTION_ADDRESSES.map(([name]) => name);
const heading = (page: Page, name: string) => page.getByRole("heading", { level: 2, name, exact: true });

test("ліворуч «Акаунти» окремо зверху, шість розділів у порядку макета, «Стан системи» окремо знизу", async ({ page }) => {
  await openCabinet(page, { at: "/settings/languages" });
  const names = await sectionIndex(page).getByRole("link").evaluateAll((nodes) => nodes.map((node) => node.textContent));
  expect(names).toEqual(["Акаунти", "01Мови пошуку", "02Якість відтворення", "03Ліміти завантажень", "04Розклад перевірок", "05Трекери", "06Сервіси", "Стан системи"]);
  const accounts = await box(sectionLink(page, "Акаунти"));
  const first = await box(sectionLink(page, "Мови пошуку"));
  expect(accounts.y + accounts.height).toBeLessThanOrEqual(first.y);
  expect(first.y - (accounts.y + accounts.height)).toBeGreaterThanOrEqual(16);
  const last = await box(sectionLink(page, "Сервіси"));
  const status = await box(sectionLink(page, "Стан системи"));
  expect(status.y).toBeGreaterThan(last.y + last.height);
  expect(status.y - (last.y + last.height)).toBeGreaterThanOrEqual(16);
});

test("кожен розділ — посилання з адресою з контракту", async ({ page }) => {
  await openCabinet(page, { at: "/settings/languages" });
  for (const [name, address] of SECTION_ADDRESSES) await expect(sectionLink(page, name)).toHaveAttribute("href", address);
  await expect(sectionLink(page, "Стан системи")).toHaveAttribute("href", STATUS_ADDRESS);
});

for (const [name, address] of SECTION_ADDRESSES) {
  test(`${address} відкриває «${name}», оновлення сторінки лишає той самий розділ`, async ({ page }) => {
    await openCabinet(page, { at: address });
    await expect(heading(page, name)).toBeVisible();
    await expect(sectionLink(page, name)).toHaveAttribute("aria-current", "page");
    await page.reload();
    await expect(heading(page, name)).toBeVisible();
    await expect(page).toHaveURL(address);
    await expect(sectionLink(page, name)).toHaveAttribute("aria-current", "page");
  });
}

test(`${STATUS_ADDRESS} відкриває «Стан системи» без меню розділів, оновлення сторінки лишає його`, async ({ page }) => {
  await openCabinet(page, { at: STATUS_ADDRESS });
  await expect(heading(page, "Стан системи")).toBeVisible();
  await expect(sectionIndex(page)).toHaveCount(0);
  await page.reload();
  await expect(heading(page, "Стан системи")).toBeVisible();
  await expect(page).toHaveURL(STATUS_ADDRESS);
});

test("зі «Стану системи» «Налаштування» веде до розділів", async ({ page }) => {
  await openCabinet(page, { at: STATUS_ADDRESS });
  await expect(enterSettings(page)).toHaveAttribute("href", "/settings/languages");
  await enterSettings(page).click();
  await expect(page).toHaveURL("/settings/languages");
  await expect(sectionIndex(page)).toBeVisible();
});

test("вибір розділу міняє адресу, а позначений лише відкритий", async ({ page }) => {
  await openCabinet(page, { at: "/settings/languages" });
  for (const name of NAMES) {
    await openSettings(page, name);
    await expect(sectionIndex(page).locator('[aria-current="page"]')).toHaveText(new RegExp(name));
  }
});

test("/account переспрямовує на «Стан системи»", async ({ page }) => {
  await openCabinet(page, { at: "/account" });
  await expect(page).toHaveURL(STATUS_ADDRESS);
  await expect(heading(page, "Стан системи")).toBeVisible();
});

test("«Стан системи»: послуги, місце й наступні перевірки, а полів налаштувань нема", async ({ page }) => {
  await openCabinet(page);
  await expect(page.getByRole("main").getByRole("region", { name: "Jellyfin", exact: true })).toBeVisible();
  await expect(page.getByRole("main").getByRole("region", { name: "Наступні перевірки", exact: true })).toBeVisible();
  await expect(page.getByRole("main").getByRole("textbox")).toHaveCount(0);
  await expect(page.getByRole("main").getByRole("link")).toHaveCount(1);
  await expect(page.getByRole("button", { name: "Зберегти й повернутися", exact: true })).toHaveCount(0);
});

test("показники «Стану системи» ведуть до своїх налаштувань: місце → ліміти, час → розклад", async ({ page }) => {
  await openCabinet(page);
  await page.getByRole("button", { name: /Можна скачати ще/ }).click();
  await expect(page).toHaveURL("/settings/limits");
  await expect(heading(page, "Ліміти завантажень")).toBeVisible();
  await sectionLink(page, "Стан системи").click();
  await page.getByRole("button", { name: /Лист очікування/ }).click();
  await expect(page).toHaveURL("/settings/schedule");
  await expect(heading(page, "Розклад перевірок")).toBeVisible();
});

test.describe("кожне чинне налаштування доступне", () => {
  const WHERE: [string, string[]][] = [
    ["Мови пошуку", ["list:Мови пошуку", "button:Додати мову"]],
    [
      "Якість відтворення",
      ["group:Мінімальна якість", "textbox:Власний бітрейт, Мбіт/с", "switch:Телевізор показує Dolby Vision", "switch:Автоматичний ремукс після скачування", "switch:Перетворювати Dolby Vision P7 на P8.1", "switch:Показувати екранки"],
    ],
    ["Ліміти завантажень", ["textbox:Ліміт скачувань, ГБ"]],
    ["Розклад перевірок", ["combobox:Часовий пояс", "list:Лист очікування", "list:Нові серії"]],
    ["Трекери", ["switch:Rutracker", "switch:Toloka", "switch:Кінохвиля"]],
  ];
  for (const [section, controls] of WHERE) {
    test(section, async ({ page }) => {
      await openCabinet(page, { form: { reads: [{ json: settingsForm({ settings: SETTINGS }) }] } });
      const main = await openSettings(page, section);
      for (const control of controls) {
        const [role, name] = control.split(":") as ["list" | "combobox" | "group" | "textbox" | "switch", string];
        await expect(main.getByRole(role, { name, exact: true }), control).toBeVisible();
      }
    });
  }

  test("Сервіси", async ({ page }) => {
    await openCabinet(page);
    const main = await openSettings(page, "Сервіси");
    await expect(main.getByRole("region", { name: "Сервіси", exact: true })).toBeVisible();
  });

  test("в одному розділі лише його налаштування: мови без якості, якість без мов", async ({ page }) => {
    await openCabinet(page);
    const main = await openSettings(page, "Мови пошуку");
    await expect(main.getByRole("group", { name: "Мінімальна якість", exact: true })).toHaveCount(0);
    await expect(main.getByRole("switch", { name: "Показувати екранки" })).toHaveCount(0);
    await openSettings(page, "Якість відтворення");
    await expect(main.getByRole("list", { name: "Мови пошуку", exact: true })).toHaveCount(0);
  });
});

test("зміна розділу не скидає чернетку", async ({ page }) => {
  await mockWall(page, []);
  await openCabinet(page);
  await openSettings(page, "Ліміти завантажень");
  await page.getByRole("textbox", { name: "Ліміт скачувань, ГБ" }).fill("90");
  await openSettings(page, "Якість відтворення");
  await page.getByRole("switch", { name: "Показувати екранки" }).click();
  await openSettings(page, "Стан системи");
  await openSettings(page, "Ліміти завантажень");
  await expect(page.getByRole("textbox", { name: "Ліміт скачувань, ГБ" })).toHaveValue("90");
  await openSettings(page, "Якість відтворення");
  await expect(page.getByRole("switch", { name: "Показувати екранки" })).toBeChecked();
});
