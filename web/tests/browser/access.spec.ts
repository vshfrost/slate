import type { BrowserContext, Page } from "@playwright/test";

import type { Account } from "../../src/account/types";
import {
  closeTab,
  focusedTabs,
  heldAnswer,
  mockAccess,
  mockAccount,
  mockServicePage,
  mockSettings,
  openedTabs,
  openSettings,
  trackTabs,
  type Answer,
} from "./support/account";
import { recordFetches, stopClock } from "./support/page";
import { expect, mockGet, test } from "./support/test";

// Доступи Prowlarr і qBittorrent з кабінету: кнопка відкриває справжню вкладку, борда подає сигнал, поки вона відкрита.
// Годинник стоїть: паузи проходять лише через `page.clock.runFor`.

const SECOND = 1000;
const BLOCKED = "Браузер не дав відкрити нову вкладку. Дозвольте її для цієї адреси й спробуйте ще раз.";

type Service = {
  name: string;
  about: string;
  path: string;
  url: string;
  // Чого не може бути в адресі вкладки.
  secrets: RegExp;
  // Текст slate, коли сервіс не працює.
  down: { code: string; message: string };
  // Налаштування, коли slate не може відкрити сервіс сам.
  unknown: { why: string; command: string; account: Partial<Account> };
};

const PROWLARR: Service = {
  name: "Prowlarr",
  about: "Додавати, змінювати, перевіряти й видаляти трекери та налаштування пошуку.",
  path: "/board/prowlarr/access",
  url: "http://prowlarr.test:8092/",
  secrets: /key|pass|token/i,
  down: { code: "prowlarr_unavailable", message: "Prowlarr не відповідає. Перевірте службу: systemctl status prowlarr" },
  unknown: {
    why: "slate не може увійти в Prowlarr сам",
    command: "slate prowlarr",
    account: { prowlarr: { available: false, command: "slate prowlarr" } },
  },
};

const QBITTORRENT: Service = {
  name: "qBittorrent",
  about: "Дивитися чергу скачувань, ставити на паузу й продовжувати, обмежувати швидкість.",
  path: "/board/qbittorrent/access",
  url: "http://qbittorrent.test:8093/",
  secrets: /key|pass|token|sid/i,
  down: {
    code: "qbittorrent_unavailable",
    message: "qBittorrent не відповідає. На сервері перевірте службу: systemctl status qbittorrent-nox.",
  },
  unknown: {
    why: "slate не знає пароля qBittorrent",
    command: "slate setup qbittorrent",
    account: { qbittorrent: { available: false, command: "slate setup qbittorrent" } },
  },
};

const card = (page: Page, service: Service) =>
  page.getByRole("main").getByRole("button", { name: `${service.name} · відкрити в новій вкладці` });

type Options = { post?: Answer | Promise<Answer>; put?: Answer; countFocus?: boolean; blocked?: boolean };

// Налаштування з доступом до одного сервісу. `blocked` — браузер не дає відкрити вкладку.
async function open(page: Page, context: BrowserContext, service: Service, { countFocus = false, blocked = false, ...answers }: Options = {}) {
  const fetches = await recordFetches(page);
  if (blocked) {
    await page.addInitScript(() => {
      window.open = () => null;
    });
  } else {
    await trackTabs(page, { countFocus });
  }
  const visits = await mockServicePage(context, service.url);
  await mockAccess(page, service.path, service.url, answers);
  await mockAccount(page);
  await mockSettings(page);
  await stopClock(page);
  await page.goto("/settings/status");
  await openSettings(page, "Сервіси");
  await expect(card(page, service)).toBeVisible();
  const sent = (method: string, path: string = service.path) => fetches(method, path);
  return { sent, visits };
}

// Натискання, після якого вкладка дійшла до сервісу.
async function press(page: Page, service: Service): Promise<Page> {
  const popup = page.waitForEvent("popup");
  await card(page, service).click();
  const tab = await popup;
  await expect(tab).toHaveURL(service.url);
  return tab;
}

for (const service of [PROWLARR, QBITTORRENT]) {
  const { name } = service;
  const other = service === PROWLARR ? QBITTORRENT : PROWLARR;

  test(`картка ${name} — кнопка з описом, не посилання з адресою`, async ({ page, context }) => {
    await open(page, context, service);
    const button = card(page, service);
    await expect(button.getByText(name, { exact: true })).toBeVisible();
    await expect(button.getByText(service.about)).toBeVisible();
    await expect(button).not.toHaveAttribute("href");
    await expect(page.getByRole("main").getByRole("link", { name: new RegExp(name) })).toHaveCount(0);
  });

  test(`без натискання борда нічого не питає в ${name} і не відкриває вкладок`, async ({ page, context }) => {
    const { sent, visits } = await open(page, context, service);
    await page.clock.runFor(30 * SECOND);
    expect(await openedTabs(page)).toBe(0);
    expect(context.pages()).toHaveLength(1);
    expect(await sent("POST")).toBe(0);
    expect(await sent("PUT")).toBe(0);
    expect(visits).toEqual([]);
  });

  test(`${name}: натискання відкриває вкладку, не чекаючи slate, просить доступ і спрямовує її на сервіс`, async ({ page, context }) => {
    const { reply, release } = heldAnswer({ json: { url: service.url } });
    const { sent, visits } = await open(page, context, service, { post: reply });
    const popup = page.waitForEvent("popup");
    await card(page, service).click();
    const tab = await popup;
    // Вкладка вже є (порожня), а slate ще не відповів: інакше браузер вважав би її спливним вікном.
    expect(visits).toEqual([]);
    expect(await sent("POST")).toBe(1);
    release();
    await expect(tab).toHaveURL(service.url);
    expect(await sent("POST")).toBe(1);
    expect(await sent("POST", other.path)).toBe(0);
  });

  test(`адреса вкладки ${name} не містить ключа, пароля чи сесії`, async ({ page, context }) => {
    await open(page, context, service);
    const tab = await press(page, service);
    expect(new URL(tab.url()).search).toBe("");
    expect(tab.url()).not.toMatch(service.secrets);
  });

  test(`поки вкладка ${name} відкрита, борда регулярно подає сигнал: не рідше разу на хвилину`, async ({ page, context }) => {
    const { sent } = await open(page, context, service);
    await press(page, service);
    await page.clock.runFor(15 * SECOND);
    const before = await sent("PUT");
    expect(before).toBeGreaterThanOrEqual(1);
    await page.clock.runFor(5 * 60 * SECOND);
    expect((await sent("PUT")) - before).toBeGreaterThanOrEqual(5);
  });

  test(`вкладку ${name} закрито → доступ закривається протягом 10 с і сигнали припиняються`, async ({ page, context }) => {
    const { sent } = await open(page, context, service);
    const tab = await press(page, service);
    await page.clock.runFor(30 * SECOND);
    await closeTab(page, tab);
    await page.clock.runFor(10 * SECOND);
    expect(await sent("DELETE")).toBe(1);
    const puts = await sent("PUT");
    await page.clock.runFor(2 * 60 * SECOND);
    expect(await sent("PUT")).toBe(puts);
    expect(await sent("DELETE")).toBe(1);
  });

  test(`кабінет закрито, вкладка ${name} відкрита → сигнали тривають`, async ({ page, context }) => {
    await mockGet(page, "/board/waitlist", { json: { items: [] } });
    const { sent } = await open(page, context, service);
    await press(page, service);
    await page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Автопошук" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Лист очікування" })).toBeVisible();
    await expect(card(page, service)).toHaveCount(0);
    await page.clock.runFor(15 * SECOND);
    const before = await sent("PUT");
    await page.clock.runFor(3 * 60 * SECOND);
    expect((await sent("PUT")) - before).toBeGreaterThanOrEqual(3);
    expect(await sent("DELETE")).toBe(0);
  });

  test(`повторне натискання, поки вкладка ${name} відкрита, повертає до неї і не просить новий доступ`, async ({ page, context }) => {
    const { sent } = await open(page, context, service, { countFocus: true });
    await press(page, service);
    await card(page, service).click();
    expect(await focusedTabs(page)).toBe(1);
    expect(await openedTabs(page)).toBe(1);
    expect(context.pages()).toHaveLength(2);
    expect(await sent("POST")).toBe(1);
  });

  test(`після закриття вкладки ${name} натискання відкриває нову і просить новий доступ`, async ({ page, context }) => {
    const { sent } = await open(page, context, service);
    const first = await press(page, service);
    await closeTab(page, first);
    await page.clock.runFor(10 * SECOND);
    await press(page, service);
    expect(await openedTabs(page)).toBe(2);
    expect(await sent("POST")).toBe(2);
  });

  const failures: [string, Answer, string][] = [
    [`${name} не працює → текст від slate`, { status: 502, json: { ...service.down, field_errors: [], correlation_id: "x" } }, service.down.message],
    [`slate не відповів на доступ до ${name} → зрозумілий текст замість мовчання`, { status: 500, json: {} }, `Не вдалося відкрити ${name}. Спробуйте ще раз.`],
  ];
  for (const [title, answer, message] of failures) {
    test(`${title}, порожня вкладка закривається, сигналів нема`, async ({ page, context }) => {
      const { reply, release } = heldAnswer(answer);
      const { sent, visits } = await open(page, context, service, { post: reply });
      const popup = page.waitForEvent("popup");
      await card(page, service).click();
      const tab = await popup;
      release();
      await expect(page.getByRole("alert")).toHaveText(message);
      await expect.poll(() => tab.isClosed()).toBe(true);
      expect(visits).toEqual([]);
      await page.clock.runFor(60 * SECOND);
      expect(await sent("PUT")).toBe(0);
    });
  }

  test(`браузер не дав відкрити вкладку ${name} → про це сказано, доступ не просять`, async ({ page, context }) => {
    const { sent } = await open(page, context, service, { blocked: true });
    await card(page, service).click();
    await expect(page.getByRole("alert")).toHaveText(BLOCKED);
    expect(await sent("POST")).toBe(0);
    expect(context.pages()).toHaveLength(1);
  });

  test(`доступ до ${name} закрито на сервері (сигнал → 404) → сигнали припиняються, людина знає, що робити`, async ({ page, context }) => {
    const { sent } = await open(page, context, service, { put: { status: 404, json: {} } });
    await press(page, service);
    await page.clock.runFor(15 * SECOND);
    await expect(page.getByRole("alert")).toHaveText(`Доступ до ${name} закрито. Натисніть ще раз.`);
    const puts = await sent("PUT");
    await page.clock.runFor(60 * SECOND);
    expect(await sent("PUT")).toBe(puts);
  });

  test(`${service.unknown.why} → кнопки нема, є команда ${service.unknown.command}`, async ({ page }) => {
    await trackTabs(page);
    await mockAccount(page, service.unknown.account);
    await mockSettings(page);
    await page.goto("/settings/status");
    const main = await openSettings(page, "Сервіси");
    await expect(main.getByText(service.unknown.command, { exact: true })).toBeVisible();
    await expect(main.getByRole("button", { name: new RegExp(name) })).toHaveCount(0);
    expect(await openedTabs(page)).toBe(0);
  });
}

test("qBittorrent і Prowlarr відкриті разом: закриття однієї вкладки не чіпає доступ до другої", async ({ page, context }) => {
  await mockServicePage(context, PROWLARR.url);
  await mockAccess(page, PROWLARR.path, PROWLARR.url);
  const { sent } = await open(page, context, QBITTORRENT);
  const qbittorrent = await press(page, QBITTORRENT);
  await press(page, PROWLARR);
  await closeTab(page, qbittorrent);
  await page.clock.runFor(10 * SECOND);
  expect(await sent("DELETE")).toBe(1);
  expect(await sent("DELETE", PROWLARR.path)).toBe(0);
  const signals = await sent("PUT");
  const others = await sent("PUT", PROWLARR.path);
  await page.clock.runFor(60 * SECOND);
  expect(await sent("PUT")).toBe(signals);
  expect(await sent("PUT", PROWLARR.path)).toBeGreaterThan(others);
});
