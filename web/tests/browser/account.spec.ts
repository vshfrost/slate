import type { Page } from "@playwright/test";

import type { Account } from "../../src/account/types";
import { account, fact, mockAccount, mockServicePage, SETTINGS } from "./support/account";
import { expect, test } from "./support/test";

// Кабінет без форми й доступів: вони в settings.spec.ts і access.spec.ts. Стани розділу — в section-states.spec.ts.

const GB = 1024 ** 3;

const main = (page: Page) => page.getByRole("main");

async function open(page: Page, patch: Partial<Account> = {}): Promise<void> {
  await mockAccount(page, patch);
  await page.goto("/account");
  await expect(page.getByText("slate 1.4.2")).toBeVisible();
}

test("показує версію slate", async ({ page }) => {
  await open(page);
});

test("Jellyfin і TorrServer — посилання з описом, що відкриваються в новій вкладці", async ({ page, context }) => {
  const { services } = account();
  expect(services).toHaveLength(2);
  for (const service of services) await mockServicePage(context, service.url);
  await open(page);
  for (const service of services) {
    const link = main(page).getByRole("link", { name: `${service.name} · відкрити в новій вкладці` });
    await expect(link).toHaveAttribute("href", service.url);
    await expect(link).toHaveAttribute("target", "_blank");
    await expect(link).toHaveAttribute("rel", /noopener/);
    await expect(link.getByText(service.description)).toBeVisible();
    const opened = context.waitForEvent("page");
    await link.click();
    const tab = await opened;
    await expect(tab).toHaveURL(service.url);
    expect(await tab.evaluate(() => window.opener === null)).toBe(true);
    await tab.close();
  }
  await expect(page).toHaveURL("/account");
});

test("адреси борди нема: у кабінеті лише два посилання", async ({ page }) => {
  await open(page);
  await expect(main(page).getByRole("link")).toHaveCount(2);
});

test("місце: зайнято, межа, скільки ще можна скачати і смуга", async ({ page }) => {
  await open(page);
  await expect(main(page).getByText("Зайнято 20 ГБ з 70 ГБ", { exact: true })).toBeVisible();
  await expect(main(page).getByText("Можна скачати ще 50 ГБ", { exact: true })).toBeVisible();
  await expect(main(page).getByRole("progressbar", { name: "Місце, зайняте slate" })).toHaveAttribute("aria-valuenow", "29");
});

test("місце: дробові гігабайти пишуться з комою", async ({ page }) => {
  await open(page, { disk: { used_bytes: 12.5 * GB, limit_bytes: 70 * GB, free_bytes: null, available_bytes: 57.5 * GB } });
  await expect(main(page).getByText("Зайнято 12,5 ГБ з 70 ГБ", { exact: true })).toBeVisible();
  await expect(main(page).getByText("Можна скачати ще 57,5 ГБ", { exact: true })).toBeVisible();
});

test("Telegram підключено → назва групи й бота", async ({ page }) => {
  await open(page);
  await expect(main(page).getByText("Підключено", { exact: true })).toBeVisible();
  await expect(fact(page, "Група")).toHaveText("Кіно на двох");
  await expect(fact(page, "Бот")).toHaveText("Кадрик · @kadr_bot");
});

test("Telegram не підключено → команда slate setup telegram", async ({ page }) => {
  await open(page, { telegram: { connected: false, group: null, bot: null, command: "slate setup telegram" } });
  await expect(main(page).getByText("slate setup telegram", { exact: true })).toBeVisible();
  await expect(fact(page, "Група")).toHaveCount(0);
});

test("налаштування: трекери, час листа й серій, часовий пояс, ремукс, Dolby Vision", async ({ page }) => {
  await open(page);
  await expect(fact(page, "Вимкнені трекери")).toHaveText("Rutracker");
  await expect(fact(page, "Лист очікування")).toHaveText("Щодня о 09:00 і 18:00");
  await expect(fact(page, "Нові серії")).toHaveText("Щодня о 08:00 і 21:15");
  await expect(fact(page, "Часовий пояс")).toHaveText("Europe/Warsaw");
  await expect(fact(page, "Ремукс")).toHaveText("Автоматично після скачування");
  await expect(fact(page, "Dolby Vision")).toHaveText("Перетворення P7 → P8.1 вимкнено");
});

test("налаштування: усі трекери ввімкнені, ремукс і Dolby Vision увімкнені", async ({ page }) => {
  await open(page, { settings: { ...SETTINGS, disabled_trackers: [], remux: true, remux_dv: true } });
  await expect(fact(page, "Вимкнені трекери")).toHaveText("немає");
  await expect(fact(page, "Ремукс")).toHaveText("Автоматично після скачування");
  await expect(fact(page, "Dolby Vision")).toHaveText("Перетворення P7 → P8.1 увімкнено");
});

test("ремукс вимкнено → так і написано", async ({ page }) => {
  await open(page, { settings: { ...SETTINGS, remux: false } });
  await expect(fact(page, "Ремукс")).toHaveText("Вимкнено");
});

test("налаштування змінює лише «Редагувати»: полів у кабінеті нема, поки форму не відкрито", async ({ page }) => {
  await open(page);
  const buttons = main(page).getByRole("button");
  await expect(buttons).toHaveCount(3);
  await expect(buttons.nth(0)).toHaveAccessibleName("Prowlarr · відкрити в новій вкладці");
  await expect(buttons.nth(1)).toHaveAccessibleName("qBittorrent · відкрити в новій вкладці");
  await expect(buttons.nth(2)).toHaveAccessibleName("Редагувати");
  for (const role of ["textbox", "checkbox", "combobox", "switch"] as const) {
    await expect(main(page).getByRole(role)).toHaveCount(0);
  }
});

test("сервіс не відповідає → кабінет відкрито, збій названо, місце «невідоме»", async ({ page }) => {
  await open(page, { disk: null, problems: [{ service: "qBittorrent", text: "qBittorrent не відповідає: місце невідоме" }] });
  await expect(main(page).getByRole("alert")).toContainText("qBittorrent не відповідає");
  await expect(main(page).getByText("Місце невідоме", { exact: true })).toBeVisible();
  await expect(main(page).getByRole("link", { name: /Jellyfin/ })).toBeVisible();
  await expect(main(page).getByRole("progressbar")).toHaveCount(0);
});

test("Telegram підключено, але не відповідає → «невідомо» замість назв і збій названо", async ({ page }) => {
  await open(page, {
    telegram: { connected: true, group: null, bot: null, command: null },
    problems: [{ service: "Telegram", text: "Telegram не відповідає: назв групи й бота нема" }],
  });
  await expect(main(page).getByRole("alert")).toContainText("Telegram не відповідає");
  await expect(fact(page, "Група")).toHaveText("невідомо");
  await expect(fact(page, "Бот")).toHaveText("невідомо");
});
