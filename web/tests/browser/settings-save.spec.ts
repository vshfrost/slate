import type { Page } from "@playwright/test";

import type { SaveBody } from "../../src/account/settingsApi";
import { mockAccount, mockSettings, openCabinet, openSettings, saveButton, sectionLink, SETTINGS, settingsForm, type Answer } from "./support/account";
import { expect, mockGet, test } from "./support/test";
import { mockWall } from "./support/wall";

// Збереження налаштувань («Зберегти й повернутися»), перевірка значень, вихід із незбереженими змінами, конфлікт.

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
const CHANGED = "Налаштування щойно змінив хтось інший. Ваші зміни не втрачено: перевірте їх і збережіть ще раз.";

async function open(page: Page, form: Form = {}, section = "Мови пошуку") {
  await mockWall(page, []);
  // Починаємо з колекції й заходимо шестернею: тоді є куди повертатися кнопкою «Назад» браузера.
  const cabinet = await openCabinet(page, { form, at: "/" });
  await page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Налаштування", exact: true }).click();
  await expect(page).toHaveURL("/settings/languages");
  await openSettings(page, section);
  return cabinet;
}

const goTo = (page: Page, section: string) => sectionLink(page, section).click();
const home = (page: Page) => expect(page).toHaveURL("/");
const limit = (page: Page) => page.getByRole("textbox", { name: LIMIT });
const leaveDialog = (page: Page) => page.getByRole("dialog", { name: "Незбережені зміни" });
const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const gear = (page: Page) => menu(page).getByRole("button", { name: "Налаштування", exact: true });

test.describe("збереження", () => {
  test("«Зберегти й повернутися» закріплено знизу вікна, навіть коли вміст короткий чи довший за екран", async ({ page }) => {
    const many = Array.from({ length: 30 }, (_, at) => `Трекер ${String(at + 1)}`);
    await open(page, { reads: [{ json: settingsForm({ trackers: many }) }] }, "Трекери");
    for (const size of [{ width: 1024, height: 600 }, { width: 1194, height: 834 }]) {
      await page.setViewportSize(size);
      for (const section of ["Трекери", "Ліміти завантажень"]) {
        await goTo(page, section);
        await expect(saveButton(page)).toBeVisible();
        const shape = await saveButton(page).boundingBox();
        expect(shape?.y, `${section} ${String(size.height)}`).toBeGreaterThan(size.height - 120);
        expect((shape?.y ?? 0) + (shape?.height ?? 0)).toBeLessThanOrEqual(size.height);
      }
    }
  });

  test("без змін кнопку вимкнено й нічого не надсилає", async ({ page }) => {
    const { saves } = await open(page);
    await expect(saveButton(page)).toBeDisabled();
    expect(await saves()).toBe(0);
  });

  test("ліміт, бітрейт, Dolby Vision, ремукс, перетворення, мінімальна якість та екранки йдуть одним запитом із ревізією, далі — повернення", async ({ page }) => {
    const { saved } = await open(page, { reads: [{ json: settingsForm({ settings: { ...SETTINGS, remux: false } }) }] }, "Ліміти завантажень");
    await limit(page).fill("90");
    await goTo(page, "Якість відтворення");
    await page.getByRole("textbox", { name: MBPS }).fill("80");
    await page.getByRole("switch", { name: "Телевізор показує Dolby Vision" }).click();
    await page.getByRole("switch", { name: "Автоматичний ремукс після скачування" }).click();
    await page.getByRole("switch", { name: "Перетворювати Dolby Vision P7 на P8.1" }).click();
    await page.getByRole("group", { name: "Найнижча якість", exact: true }).getByRole("button", { name: "4K", exact: true }).click();
    await page.getByRole("switch", { name: "Шукати екранки" }).click();
    await saveButton(page).click();
    await home(page);
    expect(saved).toEqual([
      { ...BODY, revision: "r1", download_limit_gb: 90, tv_max_mbps: 80, tv_dolby_vision: false, remux: true, remux_dv: true, min_quality: "4K", screeners: true },
    ]);
  });

  test("мови, час розкладу й трекери йдуть у запиті в чинному порядку", async ({ page }) => {
    const { saved } = await open(page);
    await page.getByRole("button", { name: "Нижче Українська", exact: true }).click();
    await page.getByRole("combobox", { name: "Нова мова" }).selectOption({ label: "Польська" });
    await page.getByRole("button", { name: "Додати мову", exact: true }).click();
    await goTo(page, "Розклад перевірок");
    await page.getByRole("button", { name: "Додати час, Лист очікування", exact: true }).click();
    await page.getByRole("textbox", { name: "Нові серії · час 1" }).fill("07:00");
    await page.getByRole("combobox", { name: "Часовий пояс" }).selectOption("UTC");
    await goTo(page, "Трекери");
    await page.getByRole("switch", { name: "Rutracker", exact: true }).click();
    await page.getByRole("switch", { name: "Toloka", exact: true }).click();
    await saveButton(page).click();
    await home(page);
    expect(saved).toEqual([
      { ...BODY, revision: "r1", languages: ["ru", "uk", "pl"], wait_times: ["09:00", "18:00", "12:00"], series_times: ["07:00", "21:15"], timezone: "UTC", disabled_trackers: ["Toloka"] },
    ]);
  });

  test("збережене повертає туди, звідки відкрили налаштування", async ({ page }) => {
    await mockWall(page, []);
    await mockGet(page, "/board/waitlist", { json: { items: [], languages: [] } });
    await mockAccount(page);
    const saved = await mockSettings(page);
    await page.goto("/wait");
    await menu(page).getByRole("link", { name: "Налаштування", exact: true }).click();
    await goTo(page, "Ліміти завантажень");
    await limit(page).fill("90");
    await saveButton(page).click();
    await expect(page).toHaveURL("/wait");
    expect(saved).toHaveLength(1);
  });

  test("нове відкриття читає налаштування заново: наступна правка йде з ревізією відповіді сервера", async ({ page }) => {
    const { saved } = await open(
      page,
      {
        reads: [{ json: settingsForm() }, { json: settingsForm({ revision: "r2", settings: { ...SETTINGS, download_limit_gb: 95 } }) }],
        saves: [{ json: settingsForm({ revision: "r2", settings: { ...SETTINGS, download_limit_gb: 95 } }) }, { json: settingsForm({ revision: "r3" }) }],
      },
      "Ліміти завантажень",
    );
    await limit(page).fill("90");
    await saveButton(page).click();
    await home(page);
    await menu(page).getByRole("link", { name: "Налаштування", exact: true }).click();
    await goTo(page, "Ліміти завантажень");
    await expect(limit(page)).toHaveValue("95");
    await limit(page).fill("60");
    await saveButton(page).click();
    await home(page);
    expect(saved.map((body) => body.revision)).toEqual(["r1", "r2"]);
    expect(saved[1]?.download_limit_gb).toBe(60);
  });

  test("Prowlarr не відповідає → решту зберегти можна, перелік вимкнених трекерів не надсилається", async ({ page }) => {
    const { saved } = await open(page, { reads: [{ json: settingsForm({ trackers: null }) }], saves: [{ json: settingsForm({ trackers: null }) }] }, "Ліміти завантажень");
    await limit(page).fill("100");
    await saveButton(page).click();
    await home(page);
    expect(saved).toHaveLength(1);
    expect(saved[0]).not.toHaveProperty("disabled_trackers");
    expect(saved[0]?.download_limit_gb).toBe(100);
  });

  test("збереження не вдалося через збій сервера → повідомлення, лишаємося на місці, правки цілі", async ({ page }) => {
    await open(page, { saves: [{ status: 500, json: { code: "internal_error" } }] }, "Ліміти завантажень");
    await limit(page).fill("90");
    await saveButton(page).click();
    await expect(page.getByRole("alert")).toHaveText("Не вдалося зберегти. Спробуйте ще раз.");
    await expect(page).toHaveURL("/settings/limits");
    await expect(limit(page)).toHaveValue("90");
    await expect(saveButton(page)).toBeEnabled();
  });

  test("«Скасувати зміни» повертає чинні значення й нічого не надсилає", async ({ page }) => {
    const { saves } = await open(page, {}, "Ліміти завантажень");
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
      const { saves } = await open(page, {}, "Ліміти завантажень");
      await limit(page).fill(value);
      await expect(limit(page)).toHaveAccessibleDescription("Вкажіть ціле число гігабайт більше нуля.");
      await expect(limit(page)).toHaveAttribute("aria-invalid", "true");
      await expect(saveButton(page)).toBeDisabled();
      expect(await saves()).toBe(0);
    });
  }

  for (const value of ["0", "100.5", "швидко"]) {
    test(`бітрейт «${value}» → пояснення біля поля, збереження вимкнено`, async ({ page }) => {
      await open(page, {}, "Якість відтворення");
      await page.getByRole("textbox", { name: MBPS }).fill(value);
      await expect(page.getByRole("textbox", { name: MBPS })).toHaveAccessibleDescription("Вкажіть ціле число Мбіт/с більше нуля.");
      await expect(saveButton(page)).toBeDisabled();
    });
  }

  test("помилку видно в меню біля розділу, а виправлення її прибирає й вмикає кнопку", async ({ page }) => {
    await open(page, {}, "Ліміти завантажень");
    await limit(page).fill("0");
    await goTo(page, "Мови пошуку");
    const marked = sectionLink(page, "Ліміти завантажень — є помилка");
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

  test("сервер відмовив (422) → його текст біля поля, відкрито розділ з помилкою, лишаємося, правки цілі", async ({ page }) => {
    await open(page, { saves: [refusal("download_limit_gb", "Ліміт замалий для вже скачаного.")] }, "Якість відтворення");
    await page.getByRole("textbox", { name: MBPS }).fill("90");
    await page.getByRole("switch", { name: "Шукати екранки" }).click();
    await goTo(page, "Ліміти завантажень");
    await limit(page).fill("5");
    await goTo(page, "Якість відтворення");
    await saveButton(page).click();
    await expect(page).toHaveURL("/settings/limits");
    await expect(limit(page)).toHaveAccessibleDescription("Ліміт замалий для вже скачаного.");
    await goTo(page, "Якість відтворення");
    await expect(page.getByRole("textbox", { name: MBPS })).toHaveValue("90");
    await expect(page.getByRole("switch", { name: "Шукати екранки" })).toBeChecked();
  });
});

test.describe("вихід із незбереженими змінами", () => {
  async function dirty(page: Page, form: Form = {}) {
    const cabinet = await open(page, form, "Ліміти завантажень");
    await limit(page).fill("90");
    return cabinet;
  }

  const exits: [string, (page: Page) => Promise<unknown>][] = [
    ["шестерня", (page) => gear(page).click()],
    ["«Назад» в меню", (page) => menu(page).getByRole("button", { name: /^Назад/ }).click()],
    ["Esc", async (page) => {
      await page.getByRole("main").getByRole("textbox").first().blur();
      await page.keyboard.press("Escape");
    }],
    ["«Назад» браузера", (page) => page.goBack()],
  ];

  for (const [how, leave] of exits) {
    test.describe(how, () => {
      test("без змін виходить одразу, без питання", async ({ page }) => {
        await open(page, {}, "Ліміти завантажень");
        await leave(page);
        await home(page);
        await expect(leaveDialog(page)).toHaveCount(0);
      });

      test("зі змінами питає: залишитися, відкинути чи зберегти й вийти; лишаємося на місці", async ({ page }) => {
        await dirty(page);
        await leave(page);
        const dialog = leaveDialog(page);
        await expect(dialog).toBeVisible();
        for (const name of ["Залишитися", "Відкинути", "Зберегти й вийти"]) await expect(dialog.getByRole("button", { name, exact: true })).toBeVisible();
        await expect(page).toHaveURL("/settings/limits");
      });

      test("«Залишитися» → налаштування на місці, введене не губиться", async ({ page }) => {
        await dirty(page);
        await leave(page);
        await leaveDialog(page).getByRole("button", { name: "Залишитися", exact: true }).click();
        await expect(leaveDialog(page)).toHaveCount(0);
        await expect(page).toHaveURL("/settings/limits");
        await expect(limit(page)).toHaveValue("90");
        await expect(saveButton(page)).toBeEnabled();
      });

      test("«Відкинути» → виходимо, нічого не збережено", async ({ page }) => {
        const { saves } = await dirty(page);
        await leave(page);
        await leaveDialog(page).getByRole("button", { name: "Відкинути", exact: true }).click();
        await home(page);
        expect(await saves()).toBe(0);
      });

      test("«Зберегти й вийти» → запит, потім виходимо", async ({ page }) => {
        const { saved } = await dirty(page);
        await leave(page);
        await leaveDialog(page).getByRole("button", { name: "Зберегти й вийти", exact: true }).click();
        await home(page);
        expect(saved).toHaveLength(1);
        expect(saved[0]?.download_limit_gb).toBe(90);
      });

      test("«Зберегти й вийти» не вдалося → лишаємося з поясненням, введене на місці", async ({ page }) => {
        await dirty(page, { saves: [refusal("download_limit_gb", "Ліміт замалий для вже скачаного.")] });
        await leave(page);
        await leaveDialog(page).getByRole("button", { name: "Зберегти й вийти", exact: true }).click();
        await expect(leaveDialog(page)).toHaveCount(0);
        await expect(page).toHaveURL("/settings/limits");
        await expect(limit(page)).toHaveValue("90");
        await expect(limit(page)).toHaveAccessibleDescription("Ліміт замалий для вже скачаного.");
      });
    });
  }

  test("Escape в питанні — те саме, що «Залишитися»", async ({ page }) => {
    await dirty(page);
    await gear(page).click();
    await expect(leaveDialog(page)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(leaveDialog(page)).toHaveCount(0);
    await expect(limit(page)).toHaveValue("90");
    await expect(page).toHaveURL("/settings/limits");
  });

  test("зміна розділу не питає: чернетка йде разом", async ({ page }) => {
    await dirty(page);
    await goTo(page, "Сервіси");
    await goTo(page, "Стан системи");
    await expect(leaveDialog(page)).toHaveCount(0);
    await expect(page).toHaveURL("/settings/status");
  });

  test("перехід через меню зі змінами теж питає; «Відкинути» веде туди, куди йшли", async ({ page }) => {
    await dirty(page);
    await menu(page).getByRole("link", { name: "Автопошук", exact: true }).click();
    await expect(leaveDialog(page)).toBeVisible();
    await expect(page).toHaveURL("/settings/limits");
    await mockGet(page, "/board/waitlist", { json: { items: [], languages: [] } });
    await leaveDialog(page).getByRole("button", { name: "Відкинути", exact: true }).click();
    await expect(page).toHaveURL("/wait");
  });

  test("перехід через меню: «Зберегти й вийти» зберігає й веде туди, куди йшли", async ({ page }) => {
    const { saved } = await dirty(page);
    await menu(page).getByRole("link", { name: "Колекція", exact: true }).click();
    await leaveDialog(page).getByRole("button", { name: "Зберегти й вийти", exact: true }).click();
    await home(page);
    await expect(leaveDialog(page)).toHaveCount(0);
    expect(saved).toHaveLength(1);
    expect(saved[0]?.download_limit_gb).toBe(90);
  });

  test("збережене вже не питає: після «Зберегти й повернутися» вихід вільний", async ({ page }) => {
    await dirty(page);
    await saveButton(page).click();
    await home(page);
    await expect(leaveDialog(page)).toHaveCount(0);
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

test.describe("налаштування змінив хтось інший", () => {
  const elsewhere = (patch: Partial<typeof SETTINGS>): Answer => ({ json: settingsForm({ revision: "r2", settings: { ...SETTINGS, ...patch } }) });

  test("409 → пояснення, що налаштування змінив хтось інший, а введене лишається; чуже, чого людина не чіпала, оновлюється", async ({ page }) => {
    await open(page, { reads: [{ json: settingsForm() }, elsewhere({ screeners: true, timezone: "UTC" })], saves: [conflict] }, "Ліміти завантажень");
    await limit(page).fill("90");
    await saveButton(page).click();
    await expect(page.getByRole("alert")).toHaveText(CHANGED);
    await expect(page).toHaveURL("/settings/limits");
    await expect(limit(page)).toHaveValue("90");
    await goTo(page, "Якість відтворення");
    await expect(page.getByRole("switch", { name: "Шукати екранки" })).toBeChecked();
    await goTo(page, "Розклад перевірок");
    await expect(page.getByRole("combobox", { name: "Часовий пояс" })).toHaveValue("UTC");
  });

  test("пояснення видно в будь-якому розділі, доки його не прибрано новою правкою", async ({ page }) => {
    await open(page, { reads: [{ json: settingsForm() }, elsewhere({})], saves: [conflict] }, "Ліміти завантажень");
    await limit(page).fill("90");
    await saveButton(page).click();
    await goTo(page, "Трекери");
    await expect(page.getByRole("alert").filter({ hasText: "змінив хтось інший" })).toBeVisible();
  });

  test("конфлікт у тому самому полі → лишається те, що ввела людина", async ({ page }) => {
    await open(page, { reads: [{ json: settingsForm() }, elsewhere({ download_limit_gb: 120 })], saves: [conflict] }, "Ліміти завантажень");
    await limit(page).fill("90");
    await saveButton(page).click();
    await expect(page.getByRole("alert")).toHaveText(CHANGED);
    await expect(limit(page)).toHaveValue("90");
  });

  test("після конфлікту кнопка надсилає нову ревізію й об'єднані значення, потім повертає", async ({ page }) => {
    const { saved } = await open(page, { reads: [{ json: settingsForm() }, elsewhere({ screeners: true })], saves: [conflict, { json: settingsForm({ revision: "r3" }) }] }, "Ліміти завантажень");
    await limit(page).fill("90");
    await saveButton(page).click();
    await expect(page.getByRole("alert")).toBeVisible();
    await saveButton(page).click();
    await home(page);
    expect(saved).toHaveLength(2);
    expect(saved[0]?.revision).toBe("r1");
    expect(saved[1]).toEqual({ ...BODY, revision: "r2", download_limit_gb: 90, screeners: true });
  });

  test("конфлікт, а нове прочитати не вдалося → про це сказано, введене на місці", async ({ page }) => {
    await open(page, { reads: [{ json: settingsForm() }, { status: 500, json: { code: "internal_error" } }], saves: [conflict] }, "Ліміти завантажень");
    await limit(page).fill("90");
    await saveButton(page).click();
    await expect(page.getByRole("alert")).toHaveText("Не вдалося зберегти. Спробуйте ще раз.");
    await expect(limit(page)).toHaveValue("90");
  });

  test("конфлікт під час «Зберегти й вийти» → лишаємося, введене не губиться", async ({ page }) => {
    await open(page, { reads: [{ json: settingsForm() }, elsewhere({ screeners: true })], saves: [conflict] }, "Ліміти завантажень");
    await limit(page).fill("90");
    await gear(page).click();
    await leaveDialog(page).getByRole("button", { name: "Зберегти й вийти", exact: true }).click();
    await expect(leaveDialog(page)).toHaveCount(0);
    await expect(page.getByRole("alert")).toHaveText(CHANGED);
    await expect(page).toHaveURL("/settings/limits");
    await expect(limit(page)).toHaveValue("90");
  });
});

test("збереження: кнопка завмирає, поки запит іде, і подвійне натискання шле один запит", async ({ page }) => {
  const { saves } = await open(page, {}, "Ліміти завантажень");
  await limit(page).fill("90");
  await saveButton(page).dblclick();
  await home(page);
  expect(await saves()).toBe(1);
});
