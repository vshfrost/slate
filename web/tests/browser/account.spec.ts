import type { Page } from "@playwright/test";

import type { Account } from "../../src/account/types";
import { enterSettings, mockAccount, openCabinet, sectionLink, STATUSES, withStatus } from "./support/account";
import { expect, test } from "./support/test";

// «Стан системи» й збої сервісів. Розділи налаштувань — settings-sections.spec.ts, збереження — settings-save.spec.ts,
// доступи Prowlarr і qBittorrent — access.spec.ts. Стани розділу — section-states.spec.ts.

const GB = 1024 ** 3;
const SERVICES = ["Jellyfin", "Prowlarr"];

const main = (page: Page) => page.getByRole("main");
const tile = (page: Page, name: string) => main(page).getByRole("region", { name, exact: true });

// Наступна перевірка — клавіша: підпис, час великими цифрами й дата.
const check = (page: Page, name: string) => main(page).getByRole("region", { name: "Наступні перевірки", exact: true }).getByRole("button", { name: new RegExp(name) });
const checkTime = (page: Page, name: string) => check(page, name).locator("time");
const checkDate = (page: Page, name: string) => check(page, name).locator("small");

async function open(page: Page, patch: Partial<Account> = {}): Promise<void> {
  await openCabinet(page, { patch });
  await expect(page.getByText("slate 1.4.2")).toBeVisible();
}

test("огляд: два сервіси, у кожного плитка зі станом", async ({ page }) => {
  await open(page);
  await expect(main(page).getByRole("region", { name: /^(Jellyfin|TorrServer|Prowlarr|qBittorrent)$/ })).toHaveCount(2);
  for (const name of SERVICES) await expect(tile(page, name)).toContainText("працює");
  for (const name of ["TorrServer", "qBittorrent", "Telegram"]) await expect(tile(page, name)).toHaveCount(0);
});

test("огляд: показує версію slate", async ({ page }) => {
  await open(page);
});

test("огляд: вільне місце на диску, ліміт, зайняте й смуга", async ({ page }) => {
  await open(page);
  const disk = main(page).getByRole("region", { name: "Місце", exact: true });
  await expect(disk.getByText("Вільно на диску 500 ГБ", { exact: true })).toBeVisible();
  await expect(disk.getByText("Ліміт 70 ГБ", { exact: true })).toBeVisible();
  await expect(disk.getByText("Використано 20 ГБ", { exact: true })).toBeVisible();
  await expect(disk.getByRole("button", { name: /Можна скачати ще 50 ГБ/ })).toBeVisible();
  await expect(disk.getByRole("progressbar", { name: "Місце, зайняте slate" })).toHaveAttribute("aria-valuenow", "29");
});

test("огляд: дробові гігабайти округлено вниз, як у «Лімітах», невідоме вільне місце так і названо", async ({ page }) => {
  await open(page, { disk: { used_bytes: 12.5 * GB, limit_bytes: 70 * GB, free_bytes: null, available_bytes: 57.5 * GB } });
  await expect(main(page).getByText("Використано 12 ГБ", { exact: true })).toBeVisible();
  await expect(main(page).getByRole("button", { name: /Можна скачати ще 57 ГБ/ })).toBeVisible();
  await expect(main(page).getByText("Вільне місце невідоме", { exact: true })).toBeVisible();
});

test("огляд: наступні перевірки листа й серій — дата й час із відповіді сервера", async ({ page }) => {
  await open(page);
  const checks = main(page).getByRole("region", { name: "Наступні перевірки", exact: true });
  await expect(checks).toBeVisible();
  await expect(checkTime(page, "Автопошук")).toHaveText("09:00");
  await expect(checkDate(page, "Автопошук")).toHaveText("29.03");
  await expect(checkTime(page, "Оновлення серіалів")).toHaveText("21:15");
  await expect(checkDate(page, "Оновлення серіалів")).toHaveText("29.03");
});

test("огляд: час перевірки береться з відповіді як є, без зсуву на пояс браузера", async ({ page }) => {
  await open(page, { next_checks: { waitlist: "2026-12-31T23:30:00-05:00", series: "2027-01-01T00:05:00+09:00" } });
  await expect(checkTime(page, "Автопошук")).toHaveText("23:30");
  await expect(checkDate(page, "Автопошук")).toHaveText("31.12");
  await expect(checkTime(page, "Оновлення серіалів")).toHaveText("00:05");
  await expect(checkDate(page, "Оновлення серіалів")).toHaveText("01.01");
});

test("сервіс не відповідає → причина в його блоці, решта кабінету працює", async ({ page }) => {
  await open(page, { statuses: withStatus("jellyfin", { state: "down", label: "не відповідає", advice: "На сервері перевірте службу: systemctl status jellyfin" }) });
  await expect(tile(page, "Jellyfin")).toContainText("не відповідає");
  await expect(tile(page, "Jellyfin")).toContainText("На сервері перевірте службу: systemctl status jellyfin");
  for (const name of SERVICES.slice(1)) await expect(tile(page, name)).toContainText("працює");
  await expect(tile(page, "Prowlarr")).not.toContainText("systemctl");
  await expect(main(page).getByRole("progressbar", { name: "Місце, зайняте slate" })).toBeVisible();
  await expect(main(page).getByRole("region", { name: "Наступні перевірки", exact: true })).toBeVisible();
});

test("сервіс не налаштовано чи потрібен вхід → у блоці стан і що зробити", async ({ page }) => {
  await open(page, {
    statuses: STATUSES.map((status) => {
      if (status.id === "prowlarr") return { ...status, state: "not_configured", label: "не налаштовано", advice: "Виконайте на сервері: slate prowlarr" };
      if (status.id === "jellyfin") return { ...status, state: "login_required", label: "потрібен вхід", advice: "Виконайте на сервері: slate setup jellyfin" };
      return status;
    }),
  });
  await expect(tile(page, "Prowlarr")).toContainText("не налаштовано");
  await expect(tile(page, "Prowlarr")).toContainText("slate prowlarr");
  await expect(tile(page, "Jellyfin")).toContainText("потрібен вхід");
  await expect(tile(page, "Jellyfin")).toContainText("slate setup jellyfin");
});

test("збій qBittorrent → його причина в блоці місця, яке «Невідомо», решта плиток працює", async ({ page }) => {
  await open(page, {
    disk: null,
    statuses: withStatus("qbittorrent", { state: "down", label: "не відповідає", advice: "На сервері перевірте службу qbittorrent-nox" }),
    problems: [{ service: "qBittorrent", text: "qBittorrent не відповідає: місце невідоме" }],
  });
  const space = main(page).getByRole("region", { name: "Місце", exact: true });
  await expect(space).toContainText("qBittorrent не відповідає: місце невідоме");
  await expect(space.getByText("Невідомо", { exact: true })).toBeVisible();
  await expect(main(page).getByRole("progressbar")).toHaveCount(0);
  await expect(tile(page, "Jellyfin")).toContainText("працює");
  await expect(tile(page, "Jellyfin")).not.toContainText("не відповідає");
});

test("кілька сервісів не працюють → кожен каже про себе, кабінет відкривається", async ({ page }) => {
  await open(page, {
    statuses: STATUSES.map((status) => (["jellyfin", "prowlarr"].includes(status.id) ? { ...status, state: "down", label: "не відповідає", advice: `Перевірте ${status.name}` } : status)),
  });
  for (const name of SERVICES) {
    await expect(tile(page, name)).toContainText("не відповідає");
    await expect(tile(page, name)).toContainText(`Перевірте ${name}`);
  }
  await enterSettings(page).click();
  await expect(page.getByRole("heading", { level: 2, name: "Мови пошуку", exact: true })).toBeVisible();
});

test("«Стан системи» — лише перегляд: полів і посилань на сервіси в ньому нема, лише вхід у налаштування", async ({ page }) => {
  await open(page);
  for (const role of ["textbox", "checkbox", "combobox", "switch"] as const) {
    await expect(main(page).getByRole(role)).toHaveCount(0);
  }
  await expect(main(page).getByRole("link")).toHaveCount(1);
  await expect(enterSettings(page)).toBeVisible();
});

test("«Налаштування» відкриває розділи, «Стан системи» в меню розділів повертає", async ({ page }) => {
  await open(page);
  await enterSettings(page).click();
  await expect(page.getByRole("heading", { level: 2, name: "Мови пошуку", exact: true })).toBeVisible();
  await expect(main(page).getByRole("region", { name: "Jellyfin", exact: true })).toHaveCount(0);
  await sectionLink(page, "Стан системи").click();
  await expect(tile(page, "Jellyfin")).toBeVisible();
  await expect(enterSettings(page)).toBeVisible();
});

test("«Стан системи» читає налаштування лише тоді, коли відкрито розділи", async ({ page }) => {
  const { reads } = await openCabinet(page);
  expect(await reads()).toBe(0);
  await enterSettings(page).click();
  await expect(page.getByRole("heading", { level: 2, name: "Мови пошуку", exact: true })).toBeVisible();
  expect(await reads()).toBe(1);
});

test("порядок плиток не залежить від порядку у відповіді: плитки йдуть у порядку Jellyfin, Prowlarr", async ({ page }) => {
  await mockAccount(page, { statuses: [...STATUSES].reverse() });
  await page.goto("/settings/status");
  await expect(tile(page, "Jellyfin")).toBeVisible();
  const names = await main(page).getByRole("region", { name: /^(Jellyfin|TorrServer|Prowlarr|qBittorrent)$/ }).evaluateAll((nodes) => nodes.map((node) => node.getAttribute("aria-label")));
  expect(names).toEqual(SERVICES);
});
