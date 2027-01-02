import type { Page } from "@playwright/test";

import { mockAccount, mockSettings, openCabinet, openSettings, saveButton, sectionLink, SETTINGS, settingsForm } from "./support/account";
import { expect, test } from "./support/test";
import { cardOf, openTitle } from "./support/title";
import { mockWall } from "./support/wall";

// Розділи «Мови пошуку» і «Якість відтворення»: додавання мови за назвою чи кодом, порядок розділу якості, бітрейт, повернення.

const withSettings = (patch: Partial<typeof SETTINGS>) => ({ reads: [{ json: settingsForm({ settings: { ...SETTINGS, ...patch } }) }] });
const open = async (page: Page, section: string, patch: Partial<typeof SETTINGS> = {}) => {
  await openCabinet(page, { form: withSettings(patch) });
  await openSettings(page, section);
};
const languageNames = (page: Page) =>
  page.getByRole("list", { name: "Мови пошуку" }).getByRole("listitem").evaluateAll((nodes) => nodes.map((node) => node.getAttribute("data-language")));
const search = (page: Page) => page.getByRole("searchbox", { name: "Назва або код мови" });
const openSearch = (page: Page) => page.getByRole("button", { name: "Додати мову", exact: true }).click();

test.describe("мови: додавання", () => {
  test("за назвою: «пол» → «Додати Польська», мова стає в кінець, пошук закривається", async ({ page }) => {
    await open(page, "Мови пошуку");
    await openSearch(page);
    await search(page).fill("пол");
    await page.getByRole("button", { name: "Додати Польська", exact: true }).click();
    expect(await languageNames(page)).toEqual(["uk", "ru", "pl"]);
    await expect(search(page)).toHaveCount(0);
  });

  test("за кодом: «DE» → «Додати Німецька»", async ({ page }) => {
    await open(page, "Мови пошуку");
    await openSearch(page);
    await search(page).fill("DE");
    await expect(page.getByRole("button", { name: /^Додати / })).toHaveCount(1);
    await page.getByRole("button", { name: "Додати Німецька", exact: true }).click();
    expect(await languageNames(page)).toEqual(["uk", "ru", "de"]);
  });

  test("Enter у полі додає першу знайдену мову", async ({ page }) => {
    await open(page, "Мови пошуку");
    await openSearch(page);
    await search(page).fill("ja");
    await page.keyboard.press("Enter");
    expect(await languageNames(page)).toEqual(["uk", "ru", "ja"]);
  });

  test("мова, що вже є, → пояснення, у списку нічого не додається", async ({ page }) => {
    await open(page, "Мови пошуку");
    await openSearch(page);
    await search(page).fill("укр");
    await expect(page.getByText("Ця мова вже є в списку.", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: /^Додати /, disabled: false })).toHaveCount(0);
    await page.keyboard.press("Enter");
    expect(await languageNames(page)).toEqual(["uk", "ru"]);
  });

  test("порожній пошук → пояснення про дубль нема", async ({ page }) => {
    await open(page, "Мови пошуку");
    await openSearch(page);
    await expect(page.getByRole("button", { name: /^Додати / }).first()).toBeVisible();
    await expect(page.getByText("Ця мова вже є в списку.", { exact: true })).toHaveCount(0);
  });

  test("широкий запит, що дає і нові мови, і наявну → пояснення нема", async ({ page }) => {
    await open(page, "Мови пошуку");
    await openSearch(page);
    await search(page).fill("ська");
    await expect(page.getByRole("button", { name: "Додати Польська", exact: true })).toBeVisible();
    await expect(page.getByText("Ця мова вже є в списку.", { exact: true })).toHaveCount(0);
  });

  test("нічого не знайдено → «Немає інших збігів.»", async ({ page }) => {
    await open(page, "Мови пошуку");
    await openSearch(page);
    await search(page).fill("клінгонська");
    await expect(page.getByText("Немає інших збігів.", { exact: true })).toBeVisible();
  });

  test("Esc у полі закриває пошук, а не налаштування", async ({ page }) => {
    await open(page, "Мови пошуку");
    await openSearch(page);
    await search(page).focus();
    await page.keyboard.press("Escape");
    await expect(search(page)).toHaveCount(0);
    await expect(page).toHaveURL("/settings/languages");
  });
});

test("мови: сказано, що перша найважливіша, а якість важливіша за мову", async ({ page }) => {
  await open(page, "Мови пошуку");
  await expect(page.getByText("Перша мова найважливіша.", { exact: false })).toBeVisible();
  await expect(page.getByText("Якість важливіша за мову.", { exact: false })).toBeVisible();
});

test.describe("якість", () => {
  test("порядок: мінімальна якість → максимальний бітрейт → екранки → сумісність", async ({ page }) => {
    await open(page, "Якість відтворення");
    const compat = page.getByRole("group", { name: "Сумісність із телевізором", exact: true });
    const marks = [
      page.getByRole("group", { name: "Мінімальна якість", exact: true }),
      page.getByRole("group", { name: "Максимальний бітрейт", exact: true }),
      page.getByRole("switch", { name: "Показувати екранки", exact: true }),
      compat,
    ];
    const tops: number[] = [];
    for (const mark of marks) tops.push((await mark.boundingBox())?.y ?? -1);
    expect([...tops].sort((a, b) => a - b)).toEqual(tops);
    expect(tops.every((top) => top >= 0)).toBe(true);
    for (const name of ["Автоматичний ремукс після скачування", "Телевізор показує Dolby Vision", "Перетворювати Dolby Vision P7 на P8.1"]) {
      await expect(compat.getByRole("switch", { name, exact: true })).toBeVisible();
    }
  });

  test("бітрейт: 50, 100, 150, 200 — кнопки, чинний позначено, власне число — у полі", async ({ page }) => {
    await open(page, "Якість відтворення", { tv_max_mbps: 100 });
    const group = page.getByRole("group", { name: "Максимальний бітрейт", exact: true });
    expect(await group.getByRole("button").allTextContents()).toEqual(["50", "100", "150", "200"]);
    await expect(group.getByRole("button", { name: "100", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(group.getByRole("button", { name: "50", exact: true })).toHaveAttribute("aria-pressed", "false");
    await group.getByRole("button", { name: "200", exact: true }).click();
    await expect(group.getByRole("button", { name: "200", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(group.getByRole("textbox", { name: "Власний бітрейт, Мбіт/с", exact: true })).toHaveValue("200");
    await group.getByRole("textbox", { name: "Власний бітрейт, Мбіт/с", exact: true }).fill("80");
    await expect(group.getByRole("button", { pressed: true })).toHaveCount(0);
  });

  for (const wrong of ["0", "-5", "1.5", "abc", ""]) {
    test(`бітрейт «${wrong}» → пояснення біля поля, зберегти не можна`, async ({ page }) => {
      await open(page, "Якість відтворення");
      const field = page.getByRole("textbox", { name: "Власний бітрейт, Мбіт/с", exact: true });
      await field.fill(wrong);
      await expect(field).toHaveAccessibleDescription("Вкажіть ціле число Мбіт/с більше нуля.");
      await expect(saveButton(page)).toBeDisabled();
      await page.getByRole("button", { name: "100", exact: true }).click();
      await expect(field).not.toHaveAttribute("aria-invalid");
      await expect(saveButton(page)).toBeEnabled();
    });
  }
});

test.describe("після збереження", () => {
  const gear = (page: Page) => page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Налаштування", exact: true });

  test("картка тайтла після повернення читає дані заново", async ({ page }) => {
    await mockWall(page, []);
    await mockAccount(page);
    const sent = await mockSettings(page);
    const reads = await openTitle(page, cardOf());
    const before = reads.length;
    await gear(page).click();
    await expect(page).toHaveURL("/settings/quality");
    await page.getByRole("button", { name: "100", exact: true }).click();
    await saveButton(page).click();
    await expect(page).toHaveURL(/\/title\//);
    expect(sent.map((body) => body.tv_max_mbps)).toEqual([100]);
    await expect.poll(() => reads.length).toBeGreaterThan(before);
  });
});

// Поведінка, що вже трималася до SL-266: лишено як охорону.
test("перетворення Dolby Vision доступне лише з увімкненим ремуксом", async ({ page }) => {
  await open(page, "Якість відтворення", { remux: false, remux_dv: false });
  const convert = page.getByRole("switch", { name: "Перетворювати Dolby Vision P7 на P8.1", exact: true });
  await expect(convert).toBeDisabled();
  await expect(page.getByText("Спочатку ввімкніть ремукс.", { exact: true })).toBeVisible();
  await page.getByRole("switch", { name: "Автоматичний ремукс після скачування", exact: true }).click();
  await expect(convert).toBeEnabled();
});

test("конструктор автопошуку після повернення питає мови заново", async ({ page }) => {
  await mockWall(page, []);
  await mockAccount(page);
  const sent = await mockSettings(page);
  let reads = 0;
  await page.route((url) => url.pathname === "/board/waitlist", (route) => {
    reads += 1;
    return route.fulfill({ json: { items: [], languages: sent.length === 0 ? ["uk", "ru"] : ["uk"] } });
  });
  await page.goto("/wait");
  await expect(page.getByRole("heading", { level: 1, name: "Автопошук" })).toBeVisible();
  await expect.poll(() => reads).toBe(1);
  await page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Налаштування", exact: true }).click();
  await expect(page).toHaveURL("/settings/schedule");
  await sectionLink(page, "Мови пошуку").click();
  await page.getByRole("button", { name: "Прибрати Російська", exact: true }).click();
  await saveButton(page).click();
  await expect(page).toHaveURL("/wait");
  expect(sent.map((body) => body.languages)).toEqual([["uk"]]);
  await expect.poll(() => reads).toBeGreaterThan(1);
});
