import type { Locator, Page } from "@playwright/test";

import { fact, mockAccount, mockSettings, SETTINGS, settingsForm, type Answer } from "./support/account";
import { recordFetches } from "./support/page";
import { expect, test } from "./support/test";

// Форма налаштувань у кабінеті.

const PATH = "/board/settings";
const WAIT = ["Лист очікування · перевірка 1", "Лист очікування · перевірка 2"] as const;
const SERIES = ["Нові серії · перевірка 1", "Нові серії · перевірка 2"] as const;
const LIMIT = "Ліміт скачувань, ГБ";
const TV_DV = "Телевізор показує Dolby Vision";
const TV_MBPS = "Найбільший бітрейт телевізора, Мбіт/с";
const DV = "Перетворювати Dolby Vision P7 на P8.1";
const REMUX = "Автоматичний ремукс після скачування";
const LANGS = "Мови пошуку";
const NEW_LANG = "Нова мова";
const QUALITY = "Найнижча якість";
const SCREENERS = "Шукати екранки";

async function open(page: Page, form: { reads?: Answer[]; saves?: Answer[] } = {}) {
  const fetches = await recordFetches(page);
  const saved = await mockSettings(page, form);
  await mockAccount(page);
  await page.goto("/account");
  await expect(page.getByRole("button", { name: "Редагувати" })).toBeVisible();
  // Скільки разів борда читала форму й зберігала її.
  const reads = () => fetches("GET", PATH);
  const saves = () => fetches("PUT", PATH);
  return { saved, reads, saves };
}

async function edit(page: Page): Promise<Locator> {
  await page.getByRole("button", { name: "Редагувати" }).click();
  const dialog = page.getByRole("dialog", { name: "Пошук і перегляд" });
  await expect(dialog).toBeVisible();
  return dialog;
}

const save = (dialog: Locator) => dialog.getByRole("button", { name: "Зберегти" }).click();
const cancel = (dialog: Locator) => dialog.getByRole("button", { name: "Скасувати" }).click();
const checkbox = (dialog: Locator, name: string) => dialog.getByRole("checkbox", { name });
const combobox = (dialog: Locator, name: string) => dialog.getByRole("combobox", { name });
const languageList = (dialog: Locator) => dialog.getByRole("list", { name: LANGS });
const languages = (dialog: Locator) => languageList(dialog).getByRole("listitem");

test("«Редагувати» → трекери, часи листа й серій, часовий пояс, ремукс і Dolby Vision з чинними значеннями", async ({ page }) => {
  await open(page, { reads: [{ json: settingsForm({ settings: { ...SETTINGS, remux_dv: true } }) }] });
  const dialog = await edit(page);
  await expect(checkbox(dialog, "Rutracker")).not.toBeChecked();
  await expect(checkbox(dialog, "Toloka")).toBeChecked();
  await expect(checkbox(dialog, "Кінохвиля")).toBeChecked();
  await expect(dialog.getByLabel(WAIT[0])).toHaveValue("09:00");
  await expect(dialog.getByLabel(WAIT[1])).toHaveValue("18:00");
  await expect(dialog.getByLabel(SERIES[0])).toHaveValue("08:00");
  await expect(dialog.getByLabel(SERIES[1])).toHaveValue("21:15");
  await expect(combobox(dialog, "Часовий пояс")).toHaveValue("Europe/Warsaw");
  await expect(checkbox(dialog, REMUX)).toBeChecked();
  await expect(checkbox(dialog, DV)).toBeChecked();
});

test("ліміт місця й профіль телевізора — з чинними значеннями", async ({ page }) => {
  await open(page, { reads: [{ json: settingsForm({ settings: { ...SETTINGS, download_limit_gb: 120, tv_dolby_vision: false, tv_max_mbps: 80 } }) }] });
  const dialog = await edit(page);
  await expect(dialog.getByLabel(LIMIT)).toHaveValue("120");
  await expect(checkbox(dialog, TV_DV)).not.toBeChecked();
  await expect(dialog.getByLabel(TV_MBPS)).toHaveValue("80");
});

test("форма читає чинні значення з сервера, а не з уже показаної сторінки", async ({ page }) => {
  const { reads } = await open(page, { reads: [{ json: settingsForm({ settings: { ...SETTINGS, timezone: "UTC" } }) }] });
  await expect(fact(page, "Часовий пояс")).toHaveText("Europe/Warsaw");
  const dialog = await edit(page);
  await expect(combobox(dialog, "Часовий пояс")).toHaveValue("UTC");
  expect(await reads()).toBe(1);
});

test("часовий пояс, якого нема в короткому переліку, лишається вибраним", async ({ page }) => {
  await open(page, { reads: [{ json: settingsForm({ settings: { ...SETTINGS, timezone: "Asia/Tokyo" } }) }] });
  const dialog = await edit(page);
  await expect(combobox(dialog, "Часовий пояс")).toHaveValue("Asia/Tokyo");
});

test("«Зберегти» → запит із новими значеннями й ревізією, вікно закрито, кабінет показує нове", async ({ page }) => {
  const next = { ...SETTINGS, disabled_trackers: ["Toloka"], wait_times: ["07:30", "19:00"], timezone: "UTC", remux_dv: true };
  const { saved, saves } = await open(page, { saves: [{ json: settingsForm({ revision: "r2", settings: next }) }] });
  const dialog = await edit(page);
  await checkbox(dialog, "Rutracker").click();
  await checkbox(dialog, "Toloka").click();
  await dialog.getByLabel(WAIT[0]).fill("07:30");
  await dialog.getByLabel(WAIT[1]).fill("19:00");
  await combobox(dialog, "Часовий пояс").selectOption("UTC");
  await checkbox(dialog, DV).click();
  await save(dialog);

  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(await saves()).toBe(1);
  expect(saved).toEqual([
    {
      revision: "r1",
      disabled_trackers: ["Toloka"],
      wait_times: ["07:30", "19:00"],
      series_times: ["08:00", "21:15"],
      timezone: "UTC",
      remux: true,
      remux_dv: true,
      download_limit_gb: 70,
      tv_dolby_vision: true,
      tv_max_mbps: 150,
      languages: ["uk", "ru"],
      min_quality: "1080p",
      screeners: false,
    },
  ]);
  await expect(fact(page, "Вимкнені трекери")).toHaveText("Toloka");
  await expect(fact(page, "Лист очікування")).toHaveText("Щодня о 07:30 і 19:00");
  await expect(fact(page, "Часовий пояс")).toHaveText("UTC");
  await expect(fact(page, "Dolby Vision")).toHaveText("Перетворення P7 → P8.1 увімкнено");
});

test("після збереження наступна правка йде з новою ревізією", async ({ page }) => {
  const second = { json: settingsForm({ revision: "r2" }) };
  const { saved } = await open(page, {
    reads: [{ json: settingsForm() }, second],
    saves: [second, { json: settingsForm({ revision: "r3" }) }],
  });
  await save(await edit(page));
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await save(await edit(page));
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(saved.map((body) => body.revision)).toEqual(["r1", "r2"]);
});

test("«Зберегти» надсилає новий ліміт і профіль телевізора, кабінет показує нове", async ({ page }) => {
  const next = { ...SETTINGS, download_limit_gb: 120, tv_dolby_vision: false, tv_max_mbps: 80 };
  const { saved } = await open(page, { saves: [{ json: settingsForm({ revision: "r2", settings: next }) }] });
  const dialog = await edit(page);
  await dialog.getByLabel(LIMIT).fill("120");
  await checkbox(dialog, TV_DV).click();
  await dialog.getByLabel(TV_MBPS).fill("80");
  await save(dialog);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(saved[0]).toMatchObject({ download_limit_gb: 120, tv_dolby_vision: false, tv_max_mbps: 80 });
  await expect(fact(page, "Місце під скачування")).toHaveText("120 ГБ");
  await expect(fact(page, "Телевізор")).toHaveText("Dolby Vision немає · до 80 Мбіт/с");
});

for (const value of ["0", "-5", "2.5", "багато", ""]) {
  test(`ліміт «${value}» → пояснення біля поля, на сервер нічого не йде`, async ({ page }) => {
    const { saves } = await open(page);
    const dialog = await edit(page);
    await dialog.getByLabel(LIMIT).fill(value);
    await save(dialog);
    await expect(dialog.getByLabel(LIMIT)).toHaveAccessibleDescription("Вкажіть ціле число гігабайт більше нуля.");
    await expect(dialog.getByLabel(LIMIT)).toHaveAttribute("aria-invalid", "true");
    expect(await saves()).toBe(0);
    await expect(dialog).toBeVisible();
  });
}

for (const value of ["0", "-1", "0.5", "швидко", ""]) {
  test(`бітрейт «${value}» → пояснення біля поля, на сервер нічого не йде`, async ({ page }) => {
    const { saves } = await open(page);
    const dialog = await edit(page);
    await dialog.getByLabel(TV_MBPS).fill(value);
    await save(dialog);
    await expect(dialog.getByLabel(TV_MBPS)).toHaveAccessibleDescription("Вкажіть ціле число Мбіт/с більше нуля.");
    await expect(dialog.getByLabel(LIMIT)).not.toHaveAttribute("aria-invalid");
    expect(await saves()).toBe(0);
  });
}

// Відмова сервера (422) щодо поля: поле з тіла відповіді, його текст і елемент форми, біля якого він має з'явитися.
const REFUSALS: [string, string, string, (dialog: Locator) => Locator][] = [
  ["disabled_trackers", "трекерів", "Невідомий трекер «Nyaa»", (dialog) => dialog.getByRole("group", { name: "Трекери для пошуку" })],
  ["wait_times", "часів листа", "Вкажіть два різні часи", (dialog) => dialog.getByLabel(WAIT[1])],
  ["series_times", "часів серій", "Час «25:00» не підходить", (dialog) => dialog.getByLabel(SERIES[1])],
  ["timezone", "часового поясу", "Невідома часова зона: Mars", (dialog) => combobox(dialog, "Часовий пояс")],
  ["remux_dv", "перетворення Dolby Vision", "Очікується true або false", (dialog) => checkbox(dialog, DV)],
  ["download_limit_gb", "ліміту", "Ліміт — ціле число гігабайт більше нуля", (dialog) => dialog.getByLabel(LIMIT)],
  ["tv_max_mbps", "бітрейту", "Потрібне ціле число більше нуля", (dialog) => dialog.getByLabel(TV_MBPS)],
  ["languages", "мов", "Невідомий код мови «xx»", languageList],
  ["min_quality", "якості", "Найнижча якість — 4K, 1080p або 720p", (dialog) => combobox(dialog, QUALITY)],
];

for (const [field, about, message, target] of REFUSALS) {
  test(`сервер відмовив щодо ${about} (422) → його текст біля цього поля, вікно лишається`, async ({ page }) => {
    const refusal = { status: 422, json: { code: "invalid_value", message, field_errors: [{ field, message }], correlation_id: "x" } };
    await open(page, { saves: [refusal] });
    const dialog = await edit(page);
    await save(dialog);
    await expect(target(dialog)).toHaveAccessibleDescription(message);
    // Лише біля поля: загального повідомлення внизу форми нема.
    await expect(dialog.getByRole("alert")).toHaveText(message);
    await expect(dialog).toBeVisible();
  });
}

test("«Скасувати» повертає ліміт і профіль телевізора, нічого не надсилає", async ({ page }) => {
  const { saves } = await open(page);
  let dialog = await edit(page);
  await dialog.getByLabel(LIMIT).fill("120");
  await checkbox(dialog, TV_DV).click();
  await cancel(dialog);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(await saves()).toBe(0);
  await expect(fact(page, "Місце під скачування")).toHaveText("70 ГБ");
  dialog = await edit(page);
  await expect(dialog.getByLabel(LIMIT)).toHaveValue("70");
  await expect(checkbox(dialog, TV_DV)).toBeChecked();
});

test("«Скасувати» → нічого не надіслано, кабінет без змін", async ({ page }) => {
  const { saves } = await open(page);
  const dialog = await edit(page);
  await checkbox(dialog, "Toloka").click();
  await dialog.getByLabel(WAIT[0]).fill("07:30");
  await cancel(dialog);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(await saves()).toBe(0);
  await expect(fact(page, "Вимкнені трекери")).toHaveText("Rutracker");
  await expect(fact(page, "Лист очікування")).toHaveText("Щодня о 09:00 і 18:00");
});

test("повторне відкриття після «Скасувати» не пам'ятає незбережених правок", async ({ page }) => {
  await open(page);
  let dialog = await edit(page);
  await dialog.getByLabel(WAIT[0]).fill("07:30");
  await cancel(dialog);
  dialog = await edit(page);
  await expect(dialog.getByLabel(WAIT[0])).toHaveValue("09:00");
});

test("усі трекери вимкнено → пояснення біля поля, на сервер нічого не йде", async ({ page }) => {
  const { saves } = await open(page);
  const dialog = await edit(page);
  await checkbox(dialog, "Toloka").click();
  await checkbox(dialog, "Кінохвиля").click();
  await save(dialog);
  await expect(dialog.getByRole("group", { name: "Трекери для пошуку" })).toHaveAccessibleDescription("Виберіть хоча б один трекер.");
  expect(await saves()).toBe(0);
  await expect(dialog).toBeVisible();
});

test("два однакові часи листа → пояснення біля поля, на сервер нічого не йде", async ({ page }) => {
  const { saves } = await open(page);
  const dialog = await edit(page);
  await dialog.getByLabel(WAIT[1]).fill("09:00");
  await save(dialog);
  await expect(dialog.getByLabel(WAIT[1])).toHaveAccessibleDescription("Вкажіть два різні часи перевірки листа.");
  await expect(dialog.getByLabel(SERIES[1])).not.toHaveAttribute("aria-invalid");
  expect(await saves()).toBe(0);
});

test("два однакові часи серій → пояснення біля поля, на сервер нічого не йде", async ({ page }) => {
  const { saves } = await open(page);
  const dialog = await edit(page);
  await dialog.getByLabel(SERIES[1]).fill("08:00");
  await save(dialog);
  await expect(dialog.getByLabel(SERIES[1])).toHaveAccessibleDescription("Вкажіть два різні часи перевірки серій.");
  expect(await saves()).toBe(0);
});

test("порожній час → пояснення біля поля", async ({ page }) => {
  const { saves } = await open(page);
  const dialog = await edit(page);
  await dialog.getByLabel(WAIT[0]).fill("");
  await save(dialog);
  await expect(dialog.getByLabel(WAIT[0])).toHaveAccessibleDescription("Вкажіть час перевірки листа.");
  expect(await saves()).toBe(0);
});

test("ремукс вимкнено → перетворення Dolby Vision недоступне й не надсилається", async ({ page }) => {
  const { saved } = await open(page, {
    reads: [{ json: settingsForm({ settings: { ...SETTINGS, remux_dv: true } }) }],
    saves: [{ json: settingsForm({ settings: { ...SETTINGS, remux: false } }) }],
  });
  const dialog = await edit(page);
  const dv = checkbox(dialog, DV);
  await expect(dv).toBeEnabled();
  await checkbox(dialog, REMUX).click();
  await expect(dv).toBeDisabled();
  await expect(dv).not.toBeChecked();
  await save(dialog);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(saved).toHaveLength(1);
  expect(saved[0]).toMatchObject({ remux: false, remux_dv: false });
});

test("ремукс уже вимкнено → перетворення Dolby Vision недоступне з початку", async ({ page }) => {
  await open(page, { reads: [{ json: settingsForm({ settings: { ...SETTINGS, remux: false } }) }] });
  const dialog = await edit(page);
  await expect(checkbox(dialog, DV)).toBeDisabled();
});

test("двоє правлять одночасно → другий бачить, що значення змінились, і нові значення", async ({ page }) => {
  const changed = { ...SETTINGS, timezone: "UTC", wait_times: ["10:00", "20:00"] };
  const conflict = { status: 409, json: { code: "settings_changed", message: "Налаштування вже змінили", field_errors: [], correlation_id: "x" } };
  const { saved } = await open(page, {
    reads: [{ json: settingsForm() }, { json: settingsForm({ revision: "r2", settings: changed }) }],
    saves: [conflict],
  });
  const dialog = await edit(page);
  await dialog.getByLabel(SERIES[0]).fill("07:00");
  await save(dialog);
  await expect(dialog.getByRole("alert")).toHaveText("Налаштування вже змінили. Нижче нові значення: перевірте їх і збережіть ще раз.");
  await expect(combobox(dialog, "Часовий пояс")).toHaveValue("UTC");
  await expect(dialog.getByLabel(WAIT[0])).toHaveValue("10:00");
  await expect(dialog.getByLabel(SERIES[0])).toHaveValue("08:00");
  await save(dialog);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(saved).toHaveLength(2);
  expect(saved[1]?.revision).toBe("r2");
});

test("Prowlarr не відповідає → перелік трекерів невідомий, решту можна зберегти без трекерів", async ({ page }) => {
  const without = { json: settingsForm({ trackers: null }) };
  const { saved } = await open(page, { reads: [without], saves: [without] });
  const dialog = await edit(page);
  await expect(dialog.getByText("Перелік трекерів зараз недоступний: Prowlarr не відповідає.")).toBeVisible();
  await expect(checkbox(dialog, "Rutracker")).toHaveCount(0);
  await save(dialog);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(saved).toHaveLength(1);
  expect(saved[0]).not.toHaveProperty("disabled_trackers");
});

test("форму не вдалося прочитати → повідомлення, а не порожня форма", async ({ page }) => {
  await open(page, { reads: [{ status: 500, json: { code: "internal_error" } }] });
  const dialog = await edit(page);
  await expect(dialog.getByText("Не вдалося завантажити налаштування")).toBeVisible();
  await expect(dialog.getByRole("checkbox")).toHaveCount(0);
});

test("збереження не вдалося через збій сервера → повідомлення, вікно й правки лишаються", async ({ page }) => {
  await open(page, { saves: [{ status: 500, json: { code: "internal_error" } }] });
  const dialog = await edit(page);
  await dialog.getByLabel(WAIT[0]).fill("07:30");
  await save(dialog);
  await expect(dialog.getByText("Не вдалося зберегти. Спробуйте ще раз.")).toBeVisible();
  await expect(dialog.getByLabel(WAIT[0])).toHaveValue("07:30");
});

test("мови, найнижча якість і екранки — з чинними значеннями, мови в збереженому порядку", async ({ page }) => {
  const settings = { ...SETTINGS, languages: ["en", "uk", "ru"], min_quality: "720p", screeners: true };
  await open(page, { reads: [{ json: settingsForm({ settings }) }] });
  const dialog = await edit(page);
  await expect(languages(dialog)).toHaveText([/^Англійська/, /^Українська/, /^Російська/]);
  await expect(combobox(dialog, QUALITY)).toHaveValue("720p");
  await expect(checkbox(dialog, SCREENERS)).toBeChecked();
});

test("якість можна вибрати лише з 4K, 1080p і 720p", async ({ page }) => {
  await open(page);
  const dialog = await edit(page);
  await expect(combobox(dialog, QUALITY).locator("option")).toHaveText(["4K", "1080p", "720p"]);
});

test("мову додають: вона стає в кінець списку й іде в запиті", async ({ page }) => {
  const { saved } = await open(page);
  const dialog = await edit(page);
  await combobox(dialog, NEW_LANG).selectOption({ label: "Англійська" });
  await dialog.getByRole("button", { name: "Додати мову" }).click();
  await expect(languages(dialog)).toHaveText([/^Українська/, /^Російська/, /^Англійська/]);
  await save(dialog);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(saved).toHaveLength(1);
  expect(saved[0]).toMatchObject({ languages: ["uk", "ru", "en"] });
});

test("мова, що вже в списку, не пропонується для додавання вдруге", async ({ page }) => {
  await open(page);
  const dialog = await edit(page);
  const options = combobox(dialog, NEW_LANG).locator("option");
  await expect(options.filter({ hasText: "Англійська" })).toHaveCount(1);
  await expect(options.filter({ hasText: "Українська" })).toHaveCount(0);
  await expect(options.filter({ hasText: "Російська" })).toHaveCount(0);
});

test("мову прибирають: решта лишається в порядку", async ({ page }) => {
  const { saved } = await open(page, { reads: [{ json: settingsForm({ settings: { ...SETTINGS, languages: ["uk", "ru", "en"] } }) }] });
  const dialog = await edit(page);
  await dialog.getByRole("button", { name: "Прибрати Російська" }).click();
  await expect(languages(dialog)).toHaveText([/^Українська/, /^Англійська/]);
  await save(dialog);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(saved).toHaveLength(1);
  expect(saved[0]).toMatchObject({ languages: ["uk", "en"] });
});

test("мову переставляють нижче й вище", async ({ page }) => {
  const { saved } = await open(page, { reads: [{ json: settingsForm({ settings: { ...SETTINGS, languages: ["uk", "ru", "en"] } }) }] });
  const dialog = await edit(page);
  await dialog.getByRole("button", { name: "Нижче Українська" }).click();
  await expect(languages(dialog)).toHaveText([/^Російська/, /^Українська/, /^Англійська/]);
  await dialog.getByRole("button", { name: "Вище Англійська" }).click();
  await expect(languages(dialog)).toHaveText([/^Російська/, /^Англійська/, /^Українська/]);
  await save(dialog);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(saved).toHaveLength(1);
  expect(saved[0]).toMatchObject({ languages: ["ru", "en", "uk"] });
});

test("перша мова не йде вище, остання — нижче", async ({ page }) => {
  await open(page);
  const dialog = await edit(page);
  await expect(dialog.getByRole("button", { name: "Вище Українська" })).toBeDisabled();
  await expect(dialog.getByRole("button", { name: "Нижче Російська" })).toBeDisabled();
});

test("мова, якої нема в короткому переліку, показується кодом і зберігається", async ({ page }) => {
  const { saved } = await open(page, { reads: [{ json: settingsForm({ settings: { ...SETTINGS, languages: ["uk", "nl"] } }) }] });
  const dialog = await edit(page);
  await expect(languages(dialog)).toHaveText([/^Українська/, /^nl/]);
  await save(dialog);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(saved).toHaveLength(1);
  expect(saved[0]).toMatchObject({ languages: ["uk", "nl"] });
});

test("усі мови прибрано → пояснення біля списку, на сервер нічого не йде", async ({ page }) => {
  const { saves } = await open(page);
  const dialog = await edit(page);
  await dialog.getByRole("button", { name: "Прибрати Українська" }).click();
  await dialog.getByRole("button", { name: "Прибрати Російська" }).click();
  await save(dialog);
  await expect(languageList(dialog)).toHaveAccessibleDescription("Залишіть хоча б одну мову.");
  expect(await saves()).toBe(0);
  await expect(dialog).toBeVisible();
});

test("«Зберегти» надсилає якість і екранки, кабінет показує мови, якість і екранки", async ({ page }) => {
  const next = { ...SETTINGS, languages: ["en", "uk"], min_quality: "4K", screeners: true };
  const { saved } = await open(page, { saves: [{ json: settingsForm({ revision: "r2", settings: next }) }] });
  const dialog = await edit(page);
  await combobox(dialog, QUALITY).selectOption("4K");
  await checkbox(dialog, SCREENERS).click();
  await save(dialog);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(saved[0]).toMatchObject({ min_quality: "4K", screeners: true });
  await expect(fact(page, LANGS)).toHaveText("Англійська, Українська");
  await expect(fact(page, QUALITY)).toHaveText("4K");
  await expect(fact(page, "Екранки")).toHaveText("Шукати");
});

test("кабінет показує мови, якість і екранки до редагування", async ({ page }) => {
  await open(page);
  await expect(fact(page, LANGS)).toHaveText("Українська, Російська");
  await expect(fact(page, QUALITY)).toHaveText("1080p");
  await expect(fact(page, "Екранки")).toHaveText("Не шукати");
});

test("«Скасувати» повертає мови, якість і екранки, нічого не надсилає", async ({ page }) => {
  const { saves } = await open(page);
  let dialog = await edit(page);
  await dialog.getByRole("button", { name: "Прибрати Російська" }).click();
  await combobox(dialog, QUALITY).selectOption("720p");
  await checkbox(dialog, SCREENERS).click();
  await cancel(dialog);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(await saves()).toBe(0);
  await expect(fact(page, LANGS)).toHaveText("Українська, Російська");
  await expect(fact(page, QUALITY)).toHaveText("1080p");
  dialog = await edit(page);
  await expect(languages(dialog)).toHaveCount(2);
  await expect(combobox(dialog, QUALITY)).toHaveValue("1080p");
  await expect(checkbox(dialog, SCREENERS)).not.toBeChecked();
});

test("Збережено три часи листа → форма показує перші два, а при збереженні третій лишається", async ({ page }) => {
  const three = { ...SETTINGS, wait_times: ["07:00", "13:00", "21:00"] };
  const { saved } = await open(page, {
    reads: [{ json: settingsForm({ settings: three }) }],
    saves: [{ json: settingsForm({ revision: "r2", settings: three }) }],
  });
  const dialog = await edit(page);
  await dialog.getByLabel(WAIT[0]).fill("08:00");
  await save(dialog);

  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(saved.map((body) => body.wait_times)).toEqual([["08:00", "13:00", "21:00"]]);
});
