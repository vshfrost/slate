import type { Locator, Page } from "@playwright/test";

import type { WaitConditions, WaitItem } from "../../src/waitlist/types";
import { spyWrites } from "./support/page";
import { expect, mockGet, mockSend, test } from "./support/test";
import { builder, CONDITIONS, entry, LANGUAGES, openBuilder, WAITLIST } from "./support/waitlist";

// Умови тайтла: категорії, збереження, конфлікт і незбережені зміни (SL-199, частина 2).

const CONDITIONS_PATH = `${WAITLIST}/w1/conditions`;
const SHOW = (page: Page, title?: string) => builder(page, title);
const category = (page: Page, name: string): Locator => SHOW(page).getByRole("group", { name, exact: true });
const box = (page: Page, name: string, value: string): Locator => category(page, name).getByRole("button", { name: value, exact: true });
const save = (page: Page) => SHOW(page).getByRole("button", { name: "Зберегти", exact: true });
const question = (page: Page) => page.getByRole("dialog", { name: "Незбережені зміни", exact: true });

const saved = (patch: Partial<WaitConditions>, version = 4): WaitItem => entry({ version, conditions: { ...CONDITIONS, ...patch } });

const TV = entry({ id: "w1", kind: "tv", season: 2 });

test.describe("категорії умов", () => {
  test("показують значення запису: роздільність, діапазон, джерело, мови, автододавання", async ({ page }) => {
    await openBuilder(page, [entry()]);
    for (const [name, values] of [
      ["Роздільність", { "720p": false, "1080p": true, "4K": true }],
      ["Діапазон", { SDR: true, HDR: true, "Dolby Vision": true }],
      ["Джерело", { екранка: false, "WEB-DL": true, "Blu-ray": true, REMUX: true }],
      ["Мови аудіо", { Українська: true, Англійська: false }],
    ] as const) {
      for (const [value, checked] of Object.entries(values)) {
        if (checked) await expect(box(page, name, value), `${name}: ${value}`).toHaveAttribute("aria-pressed", "true");
        else await expect(box(page, name, value), `${name}: ${value}`).toHaveAttribute("aria-pressed", "false");
      }
    }
    await expect(SHOW(page).getByRole("switch", { name: "Автододавання" })).toBeChecked();
  });

  test("мови — лише з кабінету й у його порядку", async ({ page }) => {
    await openBuilder(page, [entry({ conditions: { ...CONDITIONS, languages: ["en"] } })]);
    expect(await category(page, "Мови аудіо").getByRole("button").allTextContents()).toEqual(["Українська", "Англійська"]);
    await expect(category(page, "Мови аудіо").getByRole("button")).toHaveCount(LANGUAGES.length);
  });

  test("серіал показує сезон, фільм — ні", async ({ page }) => {
    await openBuilder(page, [TV]);
    await expect(SHOW(page).getByText("Сезон 2", { exact: true })).toBeVisible();
  });

  test("фільм без сезону", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await expect(SHOW(page).getByText(/Сезон/)).toHaveCount(0);
    await expect(SHOW(page).getByRole("button", { name: "Наступний сезон" })).toHaveCount(0);
  });

  test("у кожній категорії лишається хоча б одне значення", async ({ page }) => {
    await openBuilder(page, [entry()]);
    for (const [name, values] of [
      ["Роздільність", ["1080p", "4K"]],
      ["Діапазон", ["SDR", "HDR", "Dolby Vision"]],
      ["Джерело", ["WEB-DL", "Blu-ray", "REMUX"]],
    ] as const) {
      // Останнє значення не знімається: aria-disabled, тож до нього йдемо з клавіатури (клавіша може лежати під панеллю дій).
      for (const [at, value] of values.entries()) {
        if (at < values.length - 1) await box(page, name, value).click();
        else {
          await box(page, name, value).focus();
          await page.keyboard.press("Space");
        }
      }
      const left = await category(page, name).getByRole("button").evaluateAll((nodes) => nodes.filter((node) => node.getAttribute("aria-pressed") === "true").length);
      expect(left, name).toBe(1);
      await expect(category(page, name).locator('[aria-disabled="true"]'), name).toHaveCount(1);
    }
    await expect(box(page, "Мови аудіо", "Українська")).toHaveAttribute("aria-disabled", "true");
    await box(page, "Мови аудіо", "Українська").focus();
    await page.keyboard.press("Space");
    await expect(box(page, "Мови аудіо", "Українська")).toHaveAttribute("aria-pressed", "true");
  });

  test("останнє значення підказує, чому його не зняти", async ({ page }) => {
    await openBuilder(page, [entry({ conditions: { ...CONDITIONS, resolutions: ["4K"] } })]);
    await expect(category(page, "Роздільність").getByText("Лишається хоча б одне значення")).toBeVisible();
    await expect(category(page, "Діапазон").getByText("Лишається хоча б одне значення")).toHaveCount(0);
  });
});

test.describe("«Зберегти»", () => {
  test("шле вибране з версією запису й показує, що збережено", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockSend(page, "PUT", CONDITIONS_PATH, { json: saved({ resolutions: ["720p", "1080p", "4K"], auto_add: false }) });
    await openBuilder(page, [entry()]);
    await expect(save(page)).toBeDisabled();
    await box(page, "Роздільність", "720p").click();
    await SHOW(page).getByRole("switch", { name: "Автододавання" }).click();
    await save(page).click();
    await expect(SHOW(page).getByText("Збережено", { exact: true })).toBeVisible();
    expect(await sent()).toEqual([
      {
        method: "PUT",
        path: CONDITIONS_PATH,
        body: { version: 3, resolutions: ["720p", "1080p", "4K"], ranges: ["SDR", "HDR", "Dolby Vision"], sources: ["web-dl", "bluray", "remux"], languages: ["uk"], auto_add: false },
      },
    ]);
    await expect(save(page)).toBeDisabled();
  });

  test("наступне збереження шле нову версію", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockSend(page, "PUT", CONDITIONS_PATH, { json: saved({ resolutions: ["720p", "1080p", "4K"] }) });
    await openBuilder(page, [entry()]);
    await box(page, "Роздільність", "720p").click();
    await save(page).click();
    await expect(SHOW(page).getByText("Збережено", { exact: true })).toBeVisible();
    await box(page, "Діапазон", "SDR").click();
    await save(page).click();
    await expect.poll(async () => (await sent()).length).toBe(2);
    expect(((await sent())[1]?.body as { version: number }).version).toBe(4);
  });

  test("мови шле в порядку кабінету", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockSend(page, "PUT", CONDITIONS_PATH, { json: saved({ languages: ["uk", "en"] }) });
    await openBuilder(page, [entry({ conditions: { ...CONDITIONS, languages: ["en"] } })]);
    await box(page, "Мови аудіо", "Українська").click();
    await save(page).click();
    await expect(SHOW(page).getByText("Збережено", { exact: true })).toBeVisible();
    expect(((await sent())[0]?.body as WaitConditions).languages).toEqual(["uk", "en"]);
  });

  test("відмову сервера пояснює й лишає введене на місці", async ({ page }) => {
    await mockSend(page, "PUT", CONDITIONS_PATH, { status: 422, json: { code: "invalid_value", message: "«8K» не підходить" } });
    await openBuilder(page, [entry()]);
    await box(page, "Роздільність", "720p").click();
    await save(page).click();
    await expect(SHOW(page).getByRole("alert")).toHaveText("«8K» не підходить");
    await expect(box(page, "Роздільність", "720p")).toHaveAttribute("aria-pressed", "true");
    await expect(save(page)).toBeEnabled();
  });
});

test.describe("чужа зміна", () => {
  test("409 — пояснення, введене не губиться, чужі зміни в нескорегованих категоріях підтягнуто", async ({ page }) => {
    const sent = await spyWrites(page);
    let current: WaitItem[] = [entry()];
    await mockSend(page, "PUT", CONDITIONS_PATH, () => {
      // Поки людина правила, хтось інший змінив джерела й версію.
      current = [saved({ sources: ["remux"] }, 5)];
      return { status: 409, json: { code: "stale_version", message: "Запис уже змінено: очікувана версія 3, поточна 5" } };
    });
    await openBuilder(page, [entry()]);
    await mockGet(page, WAITLIST, () => ({ json: { items: current, languages: LANGUAGES } }));
    await box(page, "Роздільність", "720p").click();
    await save(page).click();

    await expect(SHOW(page).getByRole("alert")).toContainText("Хтось уже змінив ці умови");
    // Введене лишилось, а те, чого людина не чіпала, стало таким, як у чужій правці.
    await expect(box(page, "Роздільність", "720p")).toHaveAttribute("aria-pressed", "true");
    await expect(box(page, "Джерело", "REMUX")).toHaveAttribute("aria-pressed", "true");
    await expect(box(page, "Джерело", "WEB-DL")).toHaveAttribute("aria-pressed", "false");
    await expect(save(page)).toBeEnabled();

    await mockSend(page, "PUT", CONDITIONS_PATH, { json: saved({ resolutions: ["720p", "1080p", "4K"], sources: ["remux"] }, 6) });
    await save(page).click();
    await expect(SHOW(page).getByText("Збережено", { exact: true })).toBeVisible();
    const puts = (await sent()).filter((call) => call.method === "PUT");
    expect(puts.map((call) => (call.body as { version: number }).version)).toEqual([3, 5]);
    expect((puts[1]?.body as WaitConditions).resolutions).toEqual(["720p", "1080p", "4K"]);
    expect((puts[1]?.body as WaitConditions).sources).toEqual(["remux"]);
  });
});

test.describe("незбережені зміни", () => {
  test("«Перевірити зараз» попереджає, що спершу збереже їх, і зберігає перед перевіркою", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockSend(page, "PUT", CONDITIONS_PATH, { json: saved({ resolutions: ["720p", "1080p", "4K"] }) });
    await mockSend(page, "POST", `${WAITLIST}/w1/check`, { status: 202, json: { status: "checking" } });
    await openBuilder(page, [entry()]);
    const hint = SHOW(page).getByText("Спершу збережемо зміни умов");
    await expect(hint).toHaveCount(0);
    await box(page, "Роздільність", "720p").click();
    await expect(hint).toBeVisible();
    await SHOW(page).getByRole("button", { name: "Перевірити зараз", exact: true }).click();
    await expect.poll(async () => (await sent()).map((call) => `${call.method} ${call.path}`)).toEqual([`PUT ${CONDITIONS_PATH}`, `POST ${WAITLIST}/w1/check`]);
  });

  test("збереження не вдалося — перевірку не запущено", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockSend(page, "PUT", CONDITIONS_PATH, { status: 422, json: { code: "invalid_value", message: "Не підходить" } });
    await openBuilder(page, [entry()]);
    await box(page, "Роздільність", "720p").click();
    await SHOW(page).getByRole("button", { name: "Перевірити зараз", exact: true }).click();
    await expect(SHOW(page).getByRole("alert")).toHaveText("Не підходить");
    expect((await sent()).map((call) => call.method)).toEqual(["PUT"]);
  });

  test("без змін «Перевірити зараз» нічого не попереджає й не зберігає", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockSend(page, "POST", `${WAITLIST}/w1/check`, { status: 202, json: { status: "checking" } });
    await openBuilder(page, [entry()]);
    await SHOW(page).getByRole("button", { name: "Перевірити зараз", exact: true }).click();
    await expect.poll(async () => (await sent()).map((call) => call.method)).toEqual(["POST"]);
  });

  test("закриття без змін — без питання", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await SHOW(page).getByRole("button", { name: "Закрити", exact: true }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });

  test("закриття зі змінами питає: «Залишитися» лишає введене, «Відкинути» закриває", async ({ page }) => {
    const sent = await spyWrites(page);
    await openBuilder(page, [entry()]);
    await box(page, "Роздільність", "720p").click();
    await SHOW(page).getByRole("button", { name: "Закрити", exact: true }).click();
    await expect(question(page)).toBeVisible();
    await question(page).getByRole("button", { name: "Залишитися", exact: true }).click();
    await expect(question(page)).toHaveCount(0);
    await expect(box(page, "Роздільність", "720p")).toHaveAttribute("aria-pressed", "true");

    await page.keyboard.press("Escape");
    await expect(question(page)).toBeVisible();
    await question(page).getByRole("button", { name: "Відкинути", exact: true }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([]);
  });

  test("питання пропонує зберегти й закрити", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockSend(page, "PUT", CONDITIONS_PATH, { json: saved({ resolutions: ["720p", "1080p", "4K"] }) });
    await openBuilder(page, [entry()]);
    await box(page, "Роздільність", "720p").click();
    await SHOW(page).getByRole("button", { name: "Закрити", exact: true }).click();
    await question(page).getByRole("button", { name: "Зберегти", exact: true }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect((await sent()).map((call) => call.method)).toEqual(["PUT"]);
  });

  test("зміна сезону без змін умов — одразу", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockSend(page, "PUT", CONDITIONS_PATH, { json: { ...TV, version: 4, season: 3 } });
    await openBuilder(page, [TV]);
    await SHOW(page).getByRole("button", { name: "Наступний сезон" }).click();
    await expect(SHOW(page).getByText("Сезон 3", { exact: true })).toBeVisible();
    expect(((await sent())[0]?.body as { season: number }).season).toBe(3);
    await expect(question(page)).toHaveCount(0);
  });

  test("зміна сезону зі змінами питає; «Відкинути» міняє сезон з умовами сервера", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockSend(page, "PUT", CONDITIONS_PATH, { json: { ...TV, version: 4, season: 3 } });
    await openBuilder(page, [TV]);
    await box(page, "Роздільність", "720p").click();
    await SHOW(page).getByRole("button", { name: "Наступний сезон" }).click();
    await expect(question(page)).toBeVisible();
    expect(await sent()).toEqual([]);
    await question(page).getByRole("button", { name: "Відкинути", exact: true }).click();
    await expect(SHOW(page).getByText("Сезон 3", { exact: true })).toBeVisible();
    const body = (await sent())[0]?.body as WaitConditions & { season: number };
    expect(body.season).toBe(3);
    expect(body.resolutions).toEqual(["1080p", "4K"]);
    await expect(box(page, "Роздільність", "720p")).toHaveAttribute("aria-pressed", "false");
  });

  test("зміна сезону зі змінами: «Зберегти» шле і умови, і сезон", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockSend(page, "PUT", CONDITIONS_PATH, { json: { ...TV, version: 4, season: 3, conditions: { ...CONDITIONS, resolutions: ["720p", "1080p", "4K"] } } });
    await openBuilder(page, [TV]);
    await box(page, "Роздільність", "720p").click();
    await SHOW(page).getByRole("button", { name: "Наступний сезон" }).click();
    await question(page).getByRole("button", { name: "Зберегти", exact: true }).click();
    const body = (await sent())[0]?.body as WaitConditions & { season: number };
    expect(body.season).toBe(3);
    expect(body.resolutions).toEqual(["720p", "1080p", "4K"]);
  });

  test("сезон-дубль (409) — пояснення сервера, сезон не міняється", async ({ page }) => {
    await mockSend(page, "PUT", CONDITIONS_PATH, { status: 409, json: { code: "conflict", message: "Сезон 3 уже в листі" } });
    await openBuilder(page, [TV]);
    await SHOW(page).getByRole("button", { name: "Наступний сезон" }).click();
    await expect(SHOW(page).getByRole("alert")).toHaveText("Сезон 3 уже в листі");
    await expect(SHOW(page).getByText("Сезон 2", { exact: true })).toBeVisible();
  });
});
