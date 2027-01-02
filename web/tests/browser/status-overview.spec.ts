import type { Page } from "@playwright/test";

import type { Account } from "../../src/account/types";
import { openCabinet, openSettings, sectionLink, STATUSES, withStatus } from "./support/account";
import { expect, test } from "./support/test";

// «Стан системи»: п'ять показників і куди вони ведуть. Вигляд — account-overview.spec.ts, збої сервісів — account.spec.ts.

const GB = 1024 ** 3;

test.use({ viewport: { width: 1440, height: 900 } });

const main = (page: Page) => page.getByRole("main");
const tile = (page: Page, name: string) => main(page).getByRole("region", { name, exact: true });
const space = (page: Page) => main(page).getByRole("region", { name: "Місце", exact: true });
const checks = (page: Page) => main(page).getByRole("region", { name: "Наступні перевірки", exact: true });
const heading = (page: Page, name: string) => page.getByRole("heading", { level: 2, name, exact: true });

async function open(page: Page, patch: Partial<Account> = {}): Promise<void> {
  await openCabinet(page, { patch });
  await expect(page.getByText("slate 1.4.2")).toBeVisible();
}

test.describe("п'ять показників", () => {
  test("видно Jellyfin, Prowlarr, вільне місце, автопошук і оновлення серіалів", async ({ page }) => {
    await open(page);
    await expect(tile(page, "Jellyfin")).toContainText("працює");
    await expect(tile(page, "Prowlarr")).toContainText("працює");
    await expect(space(page).getByRole("button", { name: /Можна скачати ще 50 ГБ/ })).toBeVisible();
    await expect(checks(page).getByRole("button", { name: /Автопошук.*09:00/ })).toBeVisible();
    await expect(checks(page).getByRole("button", { name: /Оновлення серіалів.*21:15/ })).toBeVisible();
  });

  test("TorrServer і qBittorrent окремих плиток не мають: їхній стан у «Сервісах»", async ({ page }) => {
    await open(page);
    for (const name of ["TorrServer", "qBittorrent"]) await expect(tile(page, name)).toHaveCount(0);
  });
});

test.describe("куди веде натиск", () => {
  for (const name of ["Jellyfin", "Prowlarr"]) {
    test(`${name} → «Сервіси»`, async ({ page }) => {
      await open(page);
      await tile(page, name).getByRole("button").click();
      await expect(page).toHaveURL("/settings/services");
      await expect(heading(page, "Сервіси")).toBeVisible();
    });
  }

  test("сервіс, що не працює, теж веде в «Сервіси»", async ({ page }) => {
    await open(page, { statuses: withStatus("prowlarr", { state: "down", label: "не відповідає", advice: "Перевірте службу" }) });
    await tile(page, "Prowlarr").getByRole("button").click();
    await expect(page).toHaveURL("/settings/services");
  });

  test("вільне місце → «Ліміти завантажень»", async ({ page }) => {
    await open(page);
    await space(page).getByRole("button").click();
    await expect(page).toHaveURL("/settings/limits");
    await expect(heading(page, "Ліміти завантажень")).toBeVisible();
  });

  test("автопошук і оновлення серіалів → «Розклад перевірок»", async ({ page }) => {
    await open(page);
    await checks(page).getByRole("button", { name: /Автопошук/ }).click();
    await expect(page).toHaveURL("/settings/schedule");
    await sectionLink(page, "Стан системи").click();
    await checks(page).getByRole("button", { name: /Оновлення серіалів/ }).click();
    await expect(page).toHaveURL("/settings/schedule");
    await expect(heading(page, "Розклад перевірок")).toBeVisible();
  });

  test("Enter на сервісі з клавіатури відкриває «Сервіси»", async ({ page }) => {
    await open(page);
    await tile(page, "Jellyfin").getByRole("button").focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/settings/services");
  });
});

test.describe("місце те саме, що в «Лімітах завантажень»", () => {
  const CASES: [string, number, number | null][] = [
    ["ціле", 50 * GB, 500 * GB],
    ["дробове округлюється вниз: 40,9 → 40", Math.round(40.9 * GB), 500 * GB],
    ["обмежене диском: 30,5 → 30", Math.round(30.5 * GB), Math.round(30.5 * GB)],
    ["менше гігабайта: 0,6 → 0", Math.round(0.6 * GB), 1 * GB],
  ];
  for (const [name, available, free] of CASES) {
    test(name, async ({ page }) => {
      const disk = { used_bytes: 20 * GB, limit_bytes: 70 * GB, free_bytes: free, available_bytes: available };
      await open(page, { disk });
      const shown = Math.floor(available / GB);
      await expect(space(page).getByRole("button", { name: new RegExp(`Можна скачати ще ${String(shown)} ГБ`) })).toBeVisible();
      await space(page).getByRole("button").click();
      await expect(page.getByRole("region", { name: "Місце для завантажень" }).getByText(`Можна завантажити ще ${String(shown)} ГБ`, { exact: true })).toBeVisible();
    });
  }
});

test.describe("невідоме — «Невідомо» з причиною, а не нуль", () => {
  test("сервер не сказав про Jellyfin → «Невідомо» й причина, а не «працює»", async ({ page }) => {
    await open(page, { statuses: STATUSES.filter((status) => status.id !== "jellyfin") });
    await expect(tile(page, "Jellyfin").getByText("Невідомо", { exact: true })).toBeVisible();
    await expect(tile(page, "Jellyfin")).toContainText("Сервер не повідомив стан сервісу.");
    await expect(tile(page, "Jellyfin")).not.toContainText("працює");
    await expect(tile(page, "Prowlarr")).toContainText("працює");
  });

  test("сервер не сказав про Prowlarr → «Невідомо» й причина", async ({ page }) => {
    await open(page, { statuses: STATUSES.filter((status) => status.id !== "prowlarr") });
    await expect(tile(page, "Prowlarr").getByText("Невідомо", { exact: true })).toBeVisible();
    await expect(tile(page, "Prowlarr")).toContainText("Сервер не повідомив стан сервісу.");
  });

  test("невідомий сервіс теж веде в «Сервіси»", async ({ page }) => {
    await open(page, { statuses: [] });
    await tile(page, "Jellyfin").getByRole("button").click();
    await expect(page).toHaveURL("/settings/services");
  });

  test("місце невідоме → «Невідомо» й причина, без нуля й шкали", async ({ page }) => {
    await open(page, { disk: null });
    await expect(space(page).getByText("Невідомо", { exact: true })).toBeVisible();
    await expect(space(page)).toContainText("Не вдалося перевірити вільне місце.");
    await expect(space(page)).not.toContainText("0 ГБ");
    await expect(space(page).getByRole("progressbar")).toHaveCount(0);
  });

  test("невідоме місце теж веде в «Ліміти завантажень»", async ({ page }) => {
    await open(page, { disk: null });
    await space(page).getByRole("button").click();
    await expect(page).toHaveURL("/settings/limits");
  });

  test("час автопошуку невідомий → «Невідомо» й причина; час серіалів лишається", async ({ page }) => {
    await open(page, { next_checks: { waitlist: null, series: "2026-03-29T21:15:00+03:00" } });
    const wait = checks(page).getByRole("button", { name: /Автопошук/ });
    await expect(wait.getByText("Невідомо", { exact: true })).toBeVisible();
    await expect(wait).toContainText("Сервер не повідомив час наступної перевірки.");
    await expect(wait.locator("time")).toHaveCount(0);
    await expect(checks(page).getByRole("button", { name: /Оновлення серіалів/ }).locator("time")).toHaveText("21:15");
  });

  test("час серіалів невідомий → «Невідомо» й причина", async ({ page }) => {
    await open(page, { next_checks: { waitlist: "2026-03-29T09:00:00+03:00", series: null } });
    const series = checks(page).getByRole("button", { name: /Оновлення серіалів/ });
    await expect(series.getByText("Невідомо", { exact: true })).toBeVisible();
    await expect(series).toContainText("Сервер не повідомив час наступної перевірки.");
  });

  test("невідомий час теж веде в «Розклад перевірок»", async ({ page }) => {
    await open(page, { next_checks: { waitlist: null, series: null } });
    await checks(page).getByRole("button", { name: /Автопошук/ }).click();
    await expect(page).toHaveURL("/settings/schedule");
  });

  test("в «Розкладі перевірок» невідомий час теж не вигаданий", async ({ page }) => {
    await open(page, { next_checks: { waitlist: null, series: null } });
    await openSettings(page, "Розклад перевірок");
    await expect(page.getByText("Наступна перевірка невідома", { exact: true })).toHaveCount(2);
  });
});
