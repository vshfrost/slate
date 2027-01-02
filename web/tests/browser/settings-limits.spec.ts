import type { Page } from "@playwright/test";

import type { Disk } from "../../src/account/types";
import { openCabinet, openSettings } from "./support/account";
import { expect, test } from "./support/test";

// «Ліміти завантажень»: головна цифра, шкала й ліміт. Решта розділів — settings-sections.spec.ts.

const GB = 1024 ** 3;
const disk = (patch: Partial<Disk> = {}): Disk => ({ used_bytes: 40 * GB, limit_bytes: 100 * GB, free_bytes: 500 * GB, available_bytes: 60 * GB, ...patch });

async function open(page: Page, value: Disk | null) {
  await openCabinet(page, { patch: { disk: value } });
  await openSettings(page, "Ліміти завантажень");
  return page.getByRole("region", { name: "Місце для завантажень" });
}

test("одна головна цифра — те, що порахував сервер, а не різниця ліміту й зайнятого", async ({ page }) => {
  const space = await open(page, disk({ available_bytes: 40 * GB }));
  await expect(space.getByText("Можна завантажити ще 40 ГБ", { exact: true })).toBeVisible();
  await expect(space.getByText("60 ГБ")).toHaveCount(0);
});

test("цифра округлена вниз: 40,9 ГБ — це 40", async ({ page }) => {
  const space = await open(page, disk({ available_bytes: Math.round(40.9 * GB) }));
  await expect(space.getByText("Можна завантажити ще 40 ГБ", { exact: true })).toBeVisible();
});

test("видно шкалу, ліміт, зайнято й вільно на диску", async ({ page }) => {
  const space = await open(page, disk());
  await expect(space.getByRole("progressbar", { name: "Зайнято з ліміту" })).toHaveAttribute("aria-valuenow", "40");
  await expect(space.getByText("Ліміт 100 ГБ", { exact: true })).toBeVisible();
  await expect(space.getByText("Зайнято 40 ГБ", { exact: true })).toBeVisible();
  await expect(space.getByText("Вільно на диску 500 ГБ", { exact: true })).toBeVisible();
});

test("диск менший за залишок ліміту: цифра — диск, причина написана", async ({ page }) => {
  const space = await open(page, disk({ free_bytes: 30 * GB, available_bytes: 30 * GB }));
  await expect(space.getByText("Можна завантажити ще 30 ГБ", { exact: true })).toBeVisible();
  await expect(space.getByText("Вільно на диску 30 ГБ — менше за залишок ліміту 60 ГБ", { exact: true })).toBeVisible();
});

test("qBittorrent мовчить: значення невідоме, не 0; пояснення й «Сервіси ↗»", async ({ page }) => {
  const space = await open(page, null);
  await expect(space.getByText("Не вдалося перевірити вільне місце.", { exact: true })).toBeVisible();
  await expect(space.getByText("Можна завантажити ще")).toHaveCount(0);
  await expect(space.getByText("0 ГБ")).toHaveCount(0);
  await expect(space.getByRole("progressbar")).toHaveCount(0);
  await space.getByRole("link", { name: "Сервіси", exact: true }).click();
  await expect(page).toHaveURL("/settings/services");
});

test("біля ліміту сказано, що зменшення ліміту не видаляє файлів", async ({ page }) => {
  await open(page, disk());
  const row = page.locator(".st-line").filter({ has: page.getByRole("textbox", { name: "Ліміт скачувань, ГБ" }) });
  await expect(row.getByText(/Зменшення ліміту не видаляє файлів/)).toBeVisible();
});
