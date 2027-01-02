import type { Locator, Page } from "@playwright/test";

import type { Account } from "../../src/account/types";
import { openCabinet, openSettings, saveButton, sectionLink, SETTINGS, settingsForm, tracker, type TrackerItem } from "./support/account";
import { expect, test } from "./support/test";

// Розділ «Трекери»: те, що вже трималося до SL-270 і лишилося. Нове — settings-trackers.spec.ts.

const NAMES = ["Rutracker", "Toloka", "Knaben"];
const ITEMS: TrackerItem[] = [tracker(3, "Rutracker", { enabled: false }), tracker(7, "Toloka"), tracker(9, "Knaben")];
const FORM = { reads: [{ json: settingsForm({ trackers: NAMES }) }] };

async function open(page: Page, patch: Partial<Account> = {}, trackers: TrackerItem[] | null = ITEMS) {
  const cabinet = await openCabinet(page, { form: FORM, trackers, patch });
  const main = await openSettings(page, "Трекери");
  return { ...cabinet, main };
}

const toggle = (page: Page, name: string): Locator => page.getByRole("switch", { name, exact: true });

test("вимкнення йде в збереження, а не в Prowlarr: вимкнені — у порядку Prowlarr", async ({ page }) => {
  const { saved } = await open(page);
  await toggle(page, "Toloka").click();
  await saveButton(page).click();
  await expect.poll(() => saved.length).toBe(1);
  expect(saved[0]?.disabled_trackers).toEqual(["Rutracker", "Toloka"]);
});

test("увімкнених більше одного → усі перемикачі доступні, пояснення нема", async ({ page }) => {
  await open(page);
  await toggle(page, "Rutracker").click();
  for (const name of NAMES) await expect(toggle(page, name)).toBeEnabled();
  await expect(page.getByText("Останній увімкнений трекер вимкнути не можна", { exact: false })).toHaveCount(0);
});

test("slate не може увійти в Prowlarr → замість кнопки команда з сервера", async ({ page }) => {
  const { main } = await open(page, { prowlarr: { available: false, command: "slate prowlarr" } });
  await expect(main.getByText("slate prowlarr", { exact: true })).toBeVisible();
  await expect(main.getByRole("button", { name: "Відкрити Prowlarr", exact: true })).toHaveCount(0);
});

test("збереження з іншого розділу не міняє вимкнені трекери, коли список недоступний", async ({ page }) => {
  const { saved } = await open(page, {}, null);
  await sectionLink(page, "Ліміти завантажень").click();
  await page.getByRole("textbox", { name: "Ліміт скачувань, ГБ" }).fill("100");
  await saveButton(page).click();
  await expect.poll(() => saved.length).toBe(1);
  expect(saved[0]?.disabled_trackers).toEqual(SETTINGS.disabled_trackers);
  expect(saved[0]?.download_limit_gb).toBe(100);
});
