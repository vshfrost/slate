import type { Locator, Page } from "@playwright/test";

import type { Account, ServiceStatus } from "../../src/account/types";
import { mockAccess, mockServicePage, openCabinet, openSettings, trackTabs, withStatus } from "./support/account";
import { expect, test } from "./support/test";

// Розділ «Сервіси»: порядок, «Відкрити ↗», стан і порада. Вигляд рядків — settings-look-sections.spec.ts.

const NAMES = ["Jellyfin", "Prowlarr", "Telegram", "TorrServer", "qBittorrent"];
const PROWLARR_URL = "http://prowlarr.test:8092/";

const service = (page: Page, name: string): Locator => page.getByRole("main").getByRole("region", { name, exact: true });

async function open(page: Page, patch: Partial<Account> = {}): Promise<Locator> {
  await openCabinet(page, { patch });
  return openSettings(page, "Сервіси");
}

const only = (id: string, patch: Partial<ServiceStatus>): Partial<Account> => ({ statuses: withStatus(id, patch) });

test("порядок: Jellyfin, Prowlarr, Telegram, TorrServer, qBittorrent", async ({ page }) => {
  const main = await open(page);
  await expect(main.getByRole("heading", { level: 3 })).toHaveText(NAMES);
});

test("Jellyfin підключено → «Відкрити ↗» — посилання в новій вкладці", async ({ page, context }) => {
  const visits = await mockServicePage(context, "http://jellyfin.test:8096/");
  await open(page);
  const link = service(page, "Jellyfin").getByRole("link", { name: "Відкрити Jellyfin", exact: true });
  await expect(link).toHaveText(/^Відкрити/);
  await expect(link).toHaveAttribute("href", "http://jellyfin.test:8096/");
  await expect(link).toHaveAttribute("target", "_blank");
  await expect(link).toHaveAttribute("rel", /noopener/);
  const opened = context.waitForEvent("page");
  await link.click();
  const tab = await opened;
  await expect(tab).toHaveURL("http://jellyfin.test:8096/");
  expect(visits).toHaveLength(1);
  await expect(page).toHaveURL("/settings/services");
});

test("Prowlarr підключено → «Відкрити ↗» відкриває вкладку Prowlarr", async ({ page, context }) => {
  await trackTabs(page);
  await mockServicePage(context, PROWLARR_URL);
  await mockAccess(page, "/board/prowlarr/access", PROWLARR_URL);
  await open(page);
  const button = service(page, "Prowlarr").getByRole("button", { name: "Відкрити Prowlarr", exact: true });
  await expect(button).toHaveText(/^Відкрити/);
  const popup = page.waitForEvent("popup");
  await button.click();
  await expect(await popup).toHaveURL(PROWLARR_URL);
});

for (const id of ["jellyfin", "prowlarr"]) {
  const name = id === "jellyfin" ? "Jellyfin" : "Prowlarr";
  for (const [state, label] of [["down", "не відповідає"], ["not_configured", "не налаштовано"], ["login_required", "потрібен вхід"]] as const) {
    test(`${name} ${label} → «Відкрити» нема`, async ({ page }) => {
      await open(page, only(id, { state, label, advice: "Перевірте службу" }));
      await expect(service(page, name)).toContainText(label);
      await expect(service(page, name).getByRole("link")).toHaveCount(0);
      await expect(service(page, name).getByRole("button")).toHaveCount(0);
      await expect(service(page, name)).not.toContainText("Відкрити");
    });
  }
}

test("TorrServer, qBittorrent і Telegram → лише стан: ні посилань, ні кнопок, ні «Відкрити»", async ({ page }) => {
  await open(page);
  for (const name of ["TorrServer", "qBittorrent", "Telegram"]) {
    await expect(service(page, name), name).toContainText("працює");
    await expect(service(page, name).getByRole("link"), name).toHaveCount(0);
    await expect(service(page, name).getByRole("button"), name).toHaveCount(0);
    await expect(service(page, name), name).not.toContainText("Відкрити");
  }
});

test("сервіс працює → нічого про проблему, лише стан", async ({ page }) => {
  await open(page);
  for (const name of NAMES) {
    await expect(service(page, name), name).toContainText("працює");
    await expect(service(page, name).getByText("Що сталося", { exact: true }), name).toHaveCount(0);
    await expect(service(page, name).getByText("Що зробити", { exact: true }), name).toHaveCount(0);
  }
});

const IMPACT: Record<string, string> = {
  Jellyfin: "Каталог фільмів і серіалів і перегляд можуть бути недоступні.",
  Prowlarr: "Пошук на трекерах та перевірки можуть не виконатися.",
  Telegram: "Сповіщення в групі не надходитимуть.",
  TorrServer: "Перегляд без завантаження тимчасово недоступний.",
  qBittorrent: "Черга скачувань, пауза й обмеження швидкості недоступні.",
};

for (const [index, name] of NAMES.entries()) {
  test(`${name} не відповідає → що сталося, що не працює через це, що зробити`, async ({ page }) => {
    const id = name.toLowerCase();
    await open(page, only(id, { state: "down", label: "не відповідає", advice: `На сервері перевірте службу ${name}` }));
    const card = service(page, name);
    await expect(card).toContainText("не відповідає");
    await expect(card.locator("dt:text-is('Що сталося') + dd")).toHaveText(`${name} не відповідає.`);
    await expect(card.locator("dt:text-is('Що не працює') + dd")).toHaveText(IMPACT[name] ?? "");
    await expect(card.locator("dt:text-is('Що зробити') + dd")).toHaveText(`На сервері перевірте службу ${name}`);
    // Проблема одного сервісу не чіпає решти.
    for (const other of NAMES.filter((one) => one !== name)) await expect(service(page, other), `${other} (${String(index)})`).not.toContainText("Що сталося");
  });
}

test("збій, який назвав сервер (problems) → він і є «що сталося»", async ({ page }) => {
  await open(page, {
    ...only("qbittorrent", { state: "down", label: "не відповідає", advice: "Перевірте службу qbittorrent-nox" }),
    problems: [{ service: "qBittorrent", text: "qBittorrent не відповідає: місце невідоме" }],
  });
  await expect(service(page, "qBittorrent").locator("dt:text-is('Що сталося') + dd")).toHaveText("qBittorrent не відповідає: місце невідоме");
});

const FALLBACK = [
  ["down", "не відповідає", "Jellyfin не відповідає.", "Перевірте, чи працює Jellyfin на сервері, і оновіть сторінку."],
  ["not_configured", "не налаштовано", "Jellyfin не налаштовано.", "Підключіть Jellyfin на сервері й оновіть сторінку."],
  ["login_required", "потрібен вхід", "Jellyfin не прийняв вхід.", "Увійдіть у Jellyfin на сервері заново й оновіть сторінку."],
] as const;

for (const [state, label, happened, todo] of FALLBACK) {
  test(`${state} без поради від сервера → свої «що сталося» і «що зробити»`, async ({ page }) => {
    await open(page, only("jellyfin", { state, label, advice: null }));
    const card = service(page, "Jellyfin");
    await expect(card.locator("dt:text-is('Що сталося') + dd")).toHaveText(happened);
    await expect(card.locator("dt:text-is('Що зробити') + dd")).toHaveText(todo);
    await expect(card.locator("dt:text-is('Що не працює') + dd")).toHaveText(IMPACT["Jellyfin"] ?? "");
  });
}
