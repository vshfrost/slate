import type { Locator, Page } from "@playwright/test";

import type { Account } from "../../src/account/types";
import { mockAccess, mockServicePage, openCabinet, openSettings, settingsForm, tracker, trackTabs, withStatus, type TrackerItem } from "./support/account";
import { expect, test } from "./support/test";

// Розділ «Трекери»: рядки зі станом, вмикання, Prowlarr, чого тут нема. Перевірки — settings-trackers-check.spec.ts.

const PROWLARR_URL = "http://prowlarr.test:8092/";
const ITEMS: TrackerItem[] = [
  tracker(3, "Rutracker", { privacy: "semi_private", enabled: false }),
  tracker(7, "Toloka", { privacy: "private" }),
  tracker(9, "Knaben", { privacy: "public" }),
];
const NAMES = ["Rutracker", "Toloka", "Knaben"];
const FORM = { reads: [{ json: settingsForm({ trackers: NAMES }) }] };

async function open(page: Page, { trackers = ITEMS, patch = {} }: { trackers?: TrackerItem[] | null; patch?: Partial<Account> } = {}): Promise<Locator> {
  await openCabinet(page, { form: FORM, trackers, patch });
  return openSettings(page, "Трекери");
}

const row = (page: Page, name: string): Locator => page.getByRole("list", { name: "Трекери", exact: true }).getByRole("listitem").filter({ has: page.getByRole("switch", { name, exact: true }) });
const toggle = (page: Page, name: string): Locator => page.getByRole("switch", { name, exact: true });

test.describe("рядок трекера", () => {
  test("назва, тип і стан у кожному рядку, у порядку Prowlarr", async ({ page }) => {
    await open(page);
    await expect(page.getByRole("list", { name: "Трекери", exact: true }).getByRole("listitem")).toHaveCount(3);
    await expect(row(page, "Rutracker")).toContainText("Напівприватний");
    await expect(row(page, "Toloka")).toContainText("Приватний");
    await expect(row(page, "Knaben")).toContainText("Публічний");
  });

  test("вимкнений у slate → «Вимкнено», решта → «Працює»", async ({ page }) => {
    await open(page);
    await expect(row(page, "Rutracker")).toContainText("Вимкнено");
    await expect(row(page, "Toloka")).toContainText("Працює");
    await expect(row(page, "Knaben")).toContainText("Працює");
  });

  test("Prowlarr дав причину → «Помилка» і ця причина", async ({ page }) => {
    await open(page, { trackers: [ITEMS[0] as TrackerItem, tracker(7, "Toloka", { problem: "Prowlarr тимчасово не питає цей трекер" }), ITEMS[2] as TrackerItem] });
    await expect(row(page, "Toloka")).toContainText("Помилка");
    await expect(row(page, "Toloka")).toContainText("Prowlarr тимчасово не питає цей трекер");
    await expect(row(page, "Knaben")).not.toContainText("Помилка");
  });

  test("Prowlarr просить вхід → увімкнені трекери «Потрібен вхід», вимкнений лишається «Вимкнено»", async ({ page }) => {
    await open(page, { patch: { statuses: withStatus("prowlarr", { state: "login_required", label: "потрібен вхід", advice: "Увійдіть у Prowlarr" }) } });
    await expect(row(page, "Toloka")).toContainText("Потрібен вхід");
    await expect(row(page, "Knaben")).toContainText("Потрібен вхід");
    await expect(row(page, "Rutracker")).toContainText("Вимкнено");
  });

  test("вимкнули перемикачем → «Вимкнено» одразу, увімкнули → знову «Працює»", async ({ page }) => {
    await open(page);
    await toggle(page, "Toloka").click();
    await expect(row(page, "Toloka")).toContainText("Вимкнено");
    await toggle(page, "Toloka").click();
    await expect(row(page, "Toloka")).toContainText("Працює");
  });
});

test.describe("останній увімкнений", () => {
  test("лишився один увімкнений → його перемикач недоступний, поруч пояснення", async ({ page }) => {
    await open(page);
    await toggle(page, "Toloka").click();
    await expect(toggle(page, "Knaben")).toBeChecked();
    await expect(toggle(page, "Knaben")).toBeDisabled();
    await expect(toggle(page, "Knaben")).toHaveAccessibleDescription("Останній увімкнений трекер вимкнути не можна: пошуку потрібне хоч одне джерело.");
    await expect(row(page, "Knaben")).toContainText("Останній увімкнений трекер вимкнути не можна");
  });

  test("увімкнули ще один → останній знову можна вимкнути", async ({ page }) => {
    await open(page);
    await toggle(page, "Toloka").click();
    await expect(toggle(page, "Knaben")).toBeDisabled();
    await toggle(page, "Rutracker").click();
    await expect(toggle(page, "Knaben")).toBeEnabled();
  });
});

test.describe("список недоступний", () => {
  test("Prowlarr мовчить (items: null) → пояснення, рядків і перемикачів нема", async ({ page }) => {
    await open(page, { trackers: null });
    await expect(page.getByText("Prowlarr не відповідає: трекери змінити не можна.", { exact: true })).toBeVisible();
    await expect(page.getByRole("switch")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Перевірити всі", exact: true })).toHaveCount(0);
  });

  test("запит списку не вдався → те саме пояснення", async ({ page }) => {
    await openCabinet(page, { form: FORM, trackers: { status: 503, json: { code: "unavailable", message: "Недоступно" } } });
    await openSettings(page, "Трекери");
    await expect(page.getByText("Prowlarr не відповідає: трекери змінити не можна.", { exact: true })).toBeVisible();
    await expect(page.getByRole("switch")).toHaveCount(0);
  });

  test("поки список вантажиться → «Завантаження…»", async ({ page }) => {
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => { release = resolve; });
    await openCabinet(page, { form: FORM, trackers: ITEMS });
    await page.route((url) => url.pathname === "/board/trackers", async (route) => {
      await held;
      await route.fulfill({ json: { items: ITEMS } });
    });
    await openSettings(page, "Трекери");
    await expect(page.getByRole("main").getByText("Завантаження…", { exact: true })).toBeVisible();
    release();
    await expect(toggle(page, "Toloka")).toBeVisible();
  });
});

test.describe("Відкрити Prowlarr", () => {
  test("кнопка відкриває вкладку Prowlarr через чинний доступ", async ({ page, context }) => {
    await trackTabs(page);
    const visits = await mockServicePage(context, PROWLARR_URL);
    await mockAccess(page, "/board/prowlarr/access", PROWLARR_URL);
    const main = await open(page);
    const button = main.getByRole("button", { name: "Відкрити Prowlarr", exact: true });
    await expect(button).toHaveText(/^Відкрити Prowlarr/);
    const popup = page.waitForEvent("popup");
    await button.click();
    await expect(await popup).toHaveURL(PROWLARR_URL);
    expect(visits).toHaveLength(1);
  });

  test("доступ відмовив → причина поруч", async ({ page }) => {
    await trackTabs(page);
    await mockAccess(page, "/board/prowlarr/access", PROWLARR_URL, { post: { status: 502, json: { code: "prowlarr_unavailable", message: "Prowlarr не відповідає. Спробуйте за хвилину." } } });
    const main = await open(page);
    await expect(main.getByRole("button", { name: "Відкрити Prowlarr", exact: true })).toBeVisible();
    await main.getByRole("button", { name: "Відкрити Prowlarr", exact: true }).click();
    await expect(main.getByRole("alert")).toHaveText("Prowlarr не відповідає. Спробуйте за хвилину.");
  });

  test("Prowlarr не відповідає й список недоступний → кнопка лишається", async ({ page }) => {
    const main = await open(page, { trackers: null });
    await expect(main.getByRole("button", { name: "Відкрити Prowlarr", exact: true })).toBeEnabled();
  });
});

test.describe("чого тут нема", () => {
  test("форм додавання, каталогу, паролів і Torznab нема", async ({ page }) => {
    const main = await open(page);
    for (const name of ["Додати трекер", "Вхід у трекер"]) await expect(main.getByRole("button", { name, exact: true })).toHaveCount(0);
    await expect(main.getByRole("textbox")).toHaveCount(0);
    await expect(main.getByRole("searchbox")).toHaveCount(0);
    await expect(main.getByLabel(/пароль|torznab|каталог/i)).toHaveCount(0);
    await expect(main.getByText(/torznab/i)).toHaveCount(0);
  });
});
