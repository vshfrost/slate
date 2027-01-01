import type { Page } from "@playwright/test";

import type { SaveBody } from "../../src/account/settingsApi";
import { openCabinet, openSettings, saveButton, sectionIndex, SETTINGS, settingsForm, type Answer } from "./support/account";
import { expect, test } from "./support/test";
import { mockWall } from "./support/wall";

// Збереження налаштувань, перевірка значень, вихід із незбереженими змінами, конфлікт.

const LIMIT = "Ліміт скачувань, ГБ";
const MBPS = "Найбільший бітрейт телевізора, Мбіт/с";

type Form = { reads?: Answer[]; saves?: Answer[] };

const BODY: Omit<SaveBody, "revision"> = {
  disabled_trackers: ["Rutracker"],
  wait_times: ["09:00", "18:00"],
  series_times: ["08:00", "21:15"],
  timezone: "Europe/Warsaw",
  remux: true,
  remux_dv: false,
  download_limit_gb: 70,
  tv_dolby_vision: true,
  tv_max_mbps: 150,
  languages: ["uk", "ru"],
  min_quality: "1080p",
  screeners: false,
};

const refusal = (field: string, message: string): Answer => ({ status: 422, json: { code: "validation_failed", message: "Хибне значення", field_errors: [{ field, message }], correlation_id: "x" } });
const conflict: Answer = { status: 409, json: { code: "settings_changed", message: "Налаштування вже змінили", field_errors: [], correlation_id: "x" } };

async function open(page: Page, form: Form = {}, section = "Пошук") {
  const cabinet = await openCabinet(page, { form });
  await openSettings(page, section);
  return cabinet;
}

const goTo = (page: Page, section: string) => sectionIndex(page).getByRole("button", { name: section, exact: true }).click();
const limit = (page: Page) => page.getByRole("textbox", { name: LIMIT });
const leaveDialog = (page: Page) => page.getByRole("dialog", { name: "Незбережені зміни" });

test.describe("збереження", () => {
  test("без змін «Зберегти» вимкнено й нічого не надсилає", async ({ page }) => {
    const { saves } = await open(page);
    await expect(saveButton(page)).toBeDisabled();
    expect(await saves()).toBe(0);
  });

  test("ліміт, бітрейт, Dolby Vision, ремукс, перетворення, мінімальна якість та екранки йдуть одним запитом із ревізією", async ({ page }) => {
    const { saved } = await open(page, { reads: [{ json: settingsForm({ settings: { ...SETTINGS, remux: false } }) }] }, "Завантаження");
    await limit(page).fill("90");
    await goTo(page, "Відтворення");
    await page.getByRole("textbox", { name: MBPS }).fill("80");
    await page.getByRole("switch", { name: "Телевізор показує Dolby Vision" }).click();
    await page.getByRole("switch", { name: "Автоматичний ремукс після скачування" }).click();
    await page.getByRole("switch", { name: "Перетворювати Dolby Vision P7 на P8.1" }).click();
    await goTo(page, "Пошук");
    await page.getByRole("group", { name: "Найнижча якість", exact: true }).getByRole("button", { name: "4K", exact: true }).click();
    await page.getByRole("switch", { name: "Шукати екранки" }).click();
    await saveButton(page).click();
    await expect(page.getByRole("status")).toHaveText("Збережено");
    expect(saved).toEqual([
      { ...BODY, revision: "r1", download_limit_gb: 90, tv_max_mbps: 80, tv_dolby_vision: false, remux: true, remux_dv: true, min_quality: "4K", screeners: true },
    ]);
  });

  test("мови, час розкладу й трекери йдуть у запиті в чинному порядку", async ({ page }) => {
    const { saved } = await open(page);
    await page.getByRole("button", { name: "Нижче Українська", exact: true }).click();
    await page.getByRole("combobox", { name: "Нова мова" }).selectOption({ label: "Польська" });
    await page.getByRole("button", { name: "Додати мову", exact: true }).click();
    await goTo(page, "Розклад");
    await page.getByRole("button", { name: "Додати час, Лист очікування", exact: true }).click();
    await page.getByRole("textbox", { name: "Нові серії · час 1" }).fill("07:00");
    await page.getByRole("combobox", { name: "Часовий пояс" }).selectOption("UTC");
    await goTo(page, "Трекери");
    await page.getByRole("switch", { name: "Rutracker", exact: true }).click();
    await page.getByRole("switch", { name: "Toloka", exact: true }).click();
    await saveButton(page).click();
    await expect(page.getByRole("status")).toHaveText("Збережено");
    expect(saved).toEqual([
      { ...BODY, revision: "r1", languages: ["ru", "uk", "pl"], wait_times: ["09:00", "18:00", "12:00"], series_times: ["07:00", "21:15"], timezone: "UTC", disabled_trackers: ["Toloka"] },
    ]);
  });

  test("після збереження форма показує відповідь сервера, наступна правка йде з новою ревізією", async ({ page }) => {
    const { saved } = await open(
      page,
      { saves: [{ json: settingsForm({ revision: "r2", settings: { ...SETTINGS, download_limit_gb: 95 } }) }, { json: settingsForm({ revision: "r3" }) }] },
      "Завантаження",
    );
    await limit(page).fill("90");
    await saveButton(page).click();
    await expect(limit(page)).toHaveValue("95");
    await expect(saveButton(page)).toBeDisabled();
    await limit(page).fill("60");
    await saveButton(page).click();
    await expect(page.getByRole("status")).toHaveText("Збережено");
    expect(saved.map((body) => body.revision)).toEqual(["r1", "r2"]);
    expect(saved[1]?.download_limit_gb).toBe(60);
  });

  test("Prowlarr не відповідає → решту зберегти можна, перелік вимкнених трекерів не надсилається", async ({ page }) => {
    const { saved } = await open(page, { reads: [{ json: settingsForm({ trackers: null }) }], saves: [{ json: settingsForm({ trackers: null }) }] }, "Завантаження");
    await limit(page).fill("100");
    await saveButton(page).click();
    await expect(page.getByRole("status")).toHaveText("Збережено");
    expect(saved).toHaveLength(1);
    expect(saved[0]).not.toHaveProperty("disabled_trackers");
    expect(saved[0]?.download_limit_gb).toBe(100);
  });

  test("збереження не вдалося через збій сервера → повідомлення, правки лишаються", async ({ page }) => {
    await open(page, { saves: [{ status: 500, json: { code: "internal_error" } }] }, "Завантаження");
    await limit(page).fill("90");
    await saveButton(page).click();
    await expect(page.getByRole("alert")).toHaveText("Не вдалося зберегти. Спробуйте ще раз.");
    await expect(limit(page)).toHaveValue("90");
    await expect(saveButton(page)).toBeEnabled();
  });

  test("«Скасувати зміни» повертає чинні значення й нічого не надсилає", async ({ page }) => {
    const { saves } = await open(page, {}, "Завантаження");
    await limit(page).fill("90");
    await page.getByRole("button", { name: "Скасувати зміни", exact: true }).click();
    await expect(limit(page)).toHaveValue("70");
    await expect(saveButton(page)).toBeDisabled();
    expect(await saves()).toBe(0);
  });
});

test.describe("хибне значення", () => {
  for (const value of ["0", "-5", "1.5", "70 ГБ", "abc", "", "007"]) {
    test(`ліміт «${value}» → пояснення біля поля, збереження вимкнено, нічого не йде`, async ({ page }) => {
      const { saves } = await open(page, {}, "Завантаження");
      await limit(page).fill(value);
      await expect(limit(page)).toHaveAccessibleDescription("Вкажіть ціле число гігабайт більше нуля.");
      await expect(limit(page)).toHaveAttribute("aria-invalid", "true");
      await expect(saveButton(page)).toBeDisabled();
      expect(await saves()).toBe(0);
    });
  }

  for (const value of ["0", "100.5", "швидко"]) {
    test(`бітрейт «${value}» → пояснення біля поля, збереження вимкнено`, async ({ page }) => {
      await open(page, {}, "Відтворення");
      await page.getByRole("textbox", { name: MBPS }).fill(value);
      await expect(page.getByRole("textbox", { name: MBPS })).toHaveAccessibleDescription("Вкажіть ціле число Мбіт/с більше нуля.");
      await expect(saveButton(page)).toBeDisabled();
    });
  }

  test("помилку видно в індексі біля розділу, а виправлення її прибирає й вмикає «Зберегти»", async ({ page }) => {
    await open(page, {}, "Завантаження");
    await limit(page).fill("0");
    await goTo(page, "Пошук");
    const marked = sectionIndex(page).getByRole("button", { name: "Завантаження — є помилка", exact: true });
    await expect(marked).toBeVisible();
    await expect(saveButton(page)).toBeDisabled();
    await marked.click();
    await limit(page).fill("80");
    await expect(limit(page)).not.toHaveAttribute("aria-invalid");
    await expect(saveButton(page)).toBeEnabled();
  });

  test("усі трекери вимкнено → пояснення, збереження вимкнено", async ({ page }) => {
    await open(page, {}, "Трекери");
    await page.getByRole("switch", { name: "Toloka", exact: true }).click();
    await page.getByRole("switch", { name: "Кінохвиля", exact: true }).click();
    await expect(page.getByRole("alert")).toHaveText("Залиште ввімкненим хоча б один трекер.");
    await expect(saveButton(page)).toBeDisabled();
  });

  test("сервер відмовив (422) → його текст біля поля, відкрито розділ з помилкою, правки лишаються", async ({ page }) => {
    await open(page, { saves: [refusal("download_limit_gb", "Ліміт замалий для вже скачаного.")] }, "Відтворення");
    await page.getByRole("textbox", { name: MBPS }).fill("90");
    await goTo(page, "Пошук");
    await page.getByRole("switch", { name: "Шукати екранки" }).click();
    await goTo(page, "Завантаження");
    await limit(page).fill("5");
    await saveButton(page).click();
    await expect(limit(page)).toHaveAccessibleDescription("Ліміт замалий для вже скачаного.");
    await goTo(page, "Відтворення");
    await expect(page.getByRole("textbox", { name: MBPS })).toHaveValue("90");
    await goTo(page, "Пошук");
    await expect(page.getByRole("switch", { name: "Шукати екранки" })).toBeChecked();
  });
});

test.describe("вихід із незбереженими змінами", () => {
  async function dirty(page: Page, form: Form = {}) {
    const cabinet = await open(page, form, "Завантаження");
    await limit(page).fill("90");
    return cabinet;
  }

  test("без змін «Огляд» виходить одразу, без питання", async ({ page }) => {
    await open(page, {}, "Завантаження");
    await page.getByRole("button", { name: "Огляд", exact: true }).click();
    await expect(page.getByRole("region", { name: "Jellyfin", exact: true })).toBeVisible();
    await expect(leaveDialog(page)).toHaveCount(0);
  });

  test("зі змінами «Огляд» питає: залишитися, відкинути чи зберегти", async ({ page }) => {
    await dirty(page);
    await page.getByRole("button", { name: "Огляд", exact: true }).click();
    const dialog = leaveDialog(page);
    await expect(dialog).toBeVisible();
    for (const name of ["Залишитися", "Відкинути", "Зберегти"]) await expect(dialog.getByRole("button", { name, exact: true })).toBeVisible();
  });

  test("«Залишитися» → налаштування на місці, введене не губиться", async ({ page }) => {
    await dirty(page);
    await page.getByRole("button", { name: "Огляд", exact: true }).click();
    await leaveDialog(page).getByRole("button", { name: "Залишитися", exact: true }).click();
    await expect(leaveDialog(page)).toHaveCount(0);
    await expect(limit(page)).toHaveValue("90");
    await expect(saveButton(page)).toBeEnabled();
  });

  test("Escape в питанні — те саме, що «Залишитися»", async ({ page }) => {
    await dirty(page);
    await page.getByRole("button", { name: "Огляд", exact: true }).click();
    await expect(leaveDialog(page)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(leaveDialog(page)).toHaveCount(0);
    await expect(limit(page)).toHaveValue("90");
  });

  test("«Відкинути» → огляд, нічого не збережено, нове відкриття дає чинні значення", async ({ page }) => {
    const { saves } = await dirty(page);
    await page.getByRole("button", { name: "Огляд", exact: true }).click();
    await leaveDialog(page).getByRole("button", { name: "Відкинути", exact: true }).click();
    await expect(page.getByRole("region", { name: "Jellyfin", exact: true })).toBeVisible();
    expect(await saves()).toBe(0);
    await openSettings(page, "Завантаження");
    await expect(limit(page)).toHaveValue("70");
  });

  test("«Зберегти» → запит, потім огляд", async ({ page }) => {
    const { saved } = await dirty(page);
    await page.getByRole("button", { name: "Огляд", exact: true }).click();
    await leaveDialog(page).getByRole("button", { name: "Зберегти", exact: true }).click();
    await expect(page.getByRole("region", { name: "Jellyfin", exact: true })).toBeVisible();
    expect(saved).toHaveLength(1);
    expect(saved[0]?.download_limit_gb).toBe(90);
  });

  test("«Зберегти» не вдалося → лишаємося в налаштуваннях із поясненням, введене на місці", async ({ page }) => {
    await dirty(page, { saves: [refusal("download_limit_gb", "Ліміт замалий для вже скачаного.")] });
    await page.getByRole("button", { name: "Огляд", exact: true }).click();
    await leaveDialog(page).getByRole("button", { name: "Зберегти", exact: true }).click();
    await expect(leaveDialog(page)).toHaveCount(0);
    await expect(limit(page)).toHaveValue("90");
    await expect(limit(page)).toHaveAccessibleDescription("Ліміт замалий для вже скачаного.");
  });

  test("перехід через меню зі змінами теж питає; «Відкинути» веде туди, куди йшли", async ({ page }) => {
    await mockWall(page, []);
    await dirty(page);
    await page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Колекція" }).click();
    await expect(leaveDialog(page)).toBeVisible();
    await expect(page).toHaveURL("/account");
    await leaveDialog(page).getByRole("button", { name: "Відкинути", exact: true }).click();
    await expect(page).toHaveURL("/");
  });

  test("перехід через меню: «Зберегти» зберігає й веде туди, куди йшли", async ({ page }) => {
    await mockWall(page, []);
    const { saved } = await dirty(page);
    await page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Колекція" }).click();
    await leaveDialog(page).getByRole("button", { name: "Зберегти", exact: true }).click();
    await expect(page).toHaveURL("/");
    await expect(leaveDialog(page)).toHaveCount(0);
    expect(saved).toHaveLength(1);
    expect(saved[0]?.download_limit_gb).toBe(90);
  });

  test("перехід через меню: «Залишитися» лишає на кабінеті", async ({ page }) => {
    await mockWall(page, []);
    await dirty(page);
    await page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Колекція" }).click();
    await leaveDialog(page).getByRole("button", { name: "Залишитися", exact: true }).click();
    await expect(page).toHaveURL("/account");
    await expect(limit(page)).toHaveValue("90");
  });

  test("збережене вже не питає: після «Зберегти» вихід вільний", async ({ page }) => {
    await dirty(page);
    await saveButton(page).click();
    await expect(page.getByRole("status")).toHaveText("Збережено");
    await page.getByRole("button", { name: "Огляд", exact: true }).click();
    await expect(leaveDialog(page)).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Jellyfin", exact: true })).toBeVisible();
  });

  test("оновлення сторінки зі змінами питає браузер", async ({ page }) => {
    // Chromium питає сторінку лише тоді, коли вже знає про її слухача, а звістка про щойно доданий може відстати
    // від reload. Порожній слухач від старту сторінки прибирає цю гонку; чи питати, і далі вирішує застосунок.
    await page.addInitScript(() => { window.addEventListener("beforeunload", () => undefined); });
    await dirty(page);
    const asked = page.waitForEvent("dialog");
    void page.reload({ waitUntil: "commit" }).catch(() => undefined);
    const dialog = await asked;
    expect(dialog.type()).toBe("beforeunload");
    await dialog.dismiss();
  });
});

test.describe("налаштування змінили деінде", () => {
  const elsewhere = (patch: Partial<typeof SETTINGS>): Answer => ({ json: settingsForm({ revision: "r2", settings: { ...SETTINGS, ...patch } }) });

  test("409 → пояснення, а введене лишається; чуже, чого людина не чіпала, оновлюється", async ({ page }) => {
    await open(page, { reads: [{ json: settingsForm() }, elsewhere({ screeners: true, timezone: "UTC" })], saves: [conflict] }, "Завантаження");
    await limit(page).fill("90");
    await saveButton(page).click();
    await expect(page.getByRole("alert")).toHaveText("Налаштування вже змінили деінде. Ваші зміни не втрачено: перевірте їх і збережіть ще раз.");
    await expect(limit(page)).toHaveValue("90");
    await goTo(page, "Пошук");
    await expect(page.getByRole("switch", { name: "Шукати екранки" })).toBeChecked();
    await goTo(page, "Розклад");
    await expect(page.getByRole("combobox", { name: "Часовий пояс" })).toHaveValue("UTC");
  });

  test("конфлікт у тому самому полі → лишається те, що ввела людина", async ({ page }) => {
    await open(page, { reads: [{ json: settingsForm() }, elsewhere({ download_limit_gb: 120 })], saves: [conflict] }, "Завантаження");
    await limit(page).fill("90");
    await saveButton(page).click();
    await expect(page.getByRole("alert")).toContainText("Налаштування вже змінили деінде");
    await expect(limit(page)).toHaveValue("90");
  });

  test("після конфлікту «Зберегти» надсилає нову ревізію й об'єднані значення", async ({ page }) => {
    const { saved } = await open(page, { reads: [{ json: settingsForm() }, elsewhere({ screeners: true })], saves: [conflict, { json: settingsForm({ revision: "r3" }) }] }, "Завантаження");
    await limit(page).fill("90");
    await saveButton(page).click();
    await expect(page.getByRole("alert")).toBeVisible();
    await saveButton(page).click();
    await expect(page.getByRole("status")).toHaveText("Збережено");
    expect(saved).toHaveLength(2);
    expect(saved[0]?.revision).toBe("r1");
    expect(saved[1]).toEqual({ ...BODY, revision: "r2", download_limit_gb: 90, screeners: true });
  });

  test("конфлікт, а нове прочитати не вдалося → про це сказано, введене на місці", async ({ page }) => {
    await open(page, { reads: [{ json: settingsForm() }, { status: 500, json: { code: "internal_error" } }], saves: [conflict] }, "Завантаження");
    await limit(page).fill("90");
    await saveButton(page).click();
    await expect(page.getByRole("alert")).toHaveText("Не вдалося зберегти. Спробуйте ще раз.");
    await expect(limit(page)).toHaveValue("90");
  });

  test("конфлікт під час «Зберегти» у питанні про вихід → лишаємося, введене не губиться", async ({ page }) => {
    await open(page, { reads: [{ json: settingsForm() }, elsewhere({ screeners: true })], saves: [conflict] }, "Завантаження");
    await limit(page).fill("90");
    await page.getByRole("button", { name: "Огляд", exact: true }).click();
    await leaveDialog(page).getByRole("button", { name: "Зберегти", exact: true }).click();
    await expect(leaveDialog(page)).toHaveCount(0);
    await expect(page.getByRole("alert")).toContainText("Налаштування вже змінили деінде");
    await expect(limit(page)).toHaveValue("90");
  });
});

test("збереження: кнопка завмирає, поки запит іде, і подвійне натискання шле один запит", async ({ page }) => {
  const { saves } = await open(page, {}, "Завантаження");
  await limit(page).fill("90");
  await saveButton(page).dblclick();
  await expect(page.getByRole("status")).toHaveText("Збережено");
  expect(await saves()).toBe(1);
});
