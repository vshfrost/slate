import type { Locator, Page } from "@playwright/test";

import type { Account } from "../../src/account/types";
import { fact, mockAccess, mockServicePage, openCabinet, openSettings, sectionIndex, SETTINGS, settingsForm, trackTabs, withStatus, type Answer } from "./support/account";
import { expect, test } from "./support/test";

// Шість розділів налаштувань: що в них видно й що вони міняють у чернетці. Збереження й вихід — settings-save.spec.ts.

type Form = { reads?: Answer[]; saves?: Answer[] };
const withSettings = (patch: Partial<typeof SETTINGS>, trackers?: string[] | null): Form => ({
  reads: [{ json: settingsForm({ settings: { ...SETTINGS, ...patch }, ...(trackers === undefined ? {} : { trackers }) }) }],
});

async function open(page: Page, section: string, options: { form?: Form; patch?: Partial<Account> } = {}): Promise<Locator> {
  await openCabinet(page, options);
  return openSettings(page, section);
}

const languageList = (page: Page) => page.getByRole("list", { name: "Мови пошуку" });
const languageNames = (page: Page) => languageList(page).getByRole("listitem").evaluateAll((nodes) => nodes.map((node) => node.getAttribute("data-language")));
const times = (page: Page, group: string) => page.getByRole("list", { name: group, exact: true }).getByRole("textbox");
const timeValues = (page: Page, group: string) => times(page, group).evaluateAll((nodes) => nodes.map((node) => (node as HTMLInputElement).value));

test("шість розділів в індексі, у порядку з макета, відкритий — «Пошук»", async ({ page }) => {
  await open(page, "Пошук");
  const names = await sectionIndex(page).getByRole("button").evaluateAll((nodes) => nodes.map((node) => node.textContent));
  expect(names).toEqual(["01Пошук", "02Розклад", "03Трекери", "04Завантаження", "05Відтворення", "06Сервіси"]);
  await expect(sectionIndex(page).getByRole("button", { name: "Пошук", exact: true })).toHaveAttribute("aria-current", "true");
  await expect(sectionIndex(page).getByRole("button", { name: "Розклад", exact: true })).not.toHaveAttribute("aria-current");
});

test("перемикання розділів: показаний лише один, чернетка не губиться між ними", async ({ page }) => {
  await open(page, "Завантаження");
  await page.getByRole("textbox", { name: "Ліміт скачувань, ГБ" }).fill("90");
  await sectionIndex(page).getByRole("button", { name: "Відтворення", exact: true }).click();
  await expect(page.getByRole("textbox", { name: "Ліміт скачувань, ГБ" })).toHaveCount(0);
  await expect(page.getByRole("textbox", { name: "Найбільший бітрейт телевізора, Мбіт/с" })).toBeVisible();
  await sectionIndex(page).getByRole("button", { name: "Завантаження", exact: true }).click();
  await expect(page.getByRole("textbox", { name: "Ліміт скачувань, ГБ" })).toHaveValue("90");
});

test.describe("пошук: мови", () => {
  test("мови в збереженому порядку, мова поза коротким переліком — кодом", async ({ page }) => {
    await open(page, "Пошук", { form: withSettings({ languages: ["uk", "xx", "en"] }) });
    await expect(languageList(page).getByRole("listitem")).toHaveText([/Українська/, /xx/, /Англійська/]);
    expect(await languageNames(page)).toEqual(["uk", "xx", "en"]);
  });

  test("додати мову: стає в кінець списку, мова, що вже є, не пропонується", async ({ page }) => {
    await open(page, "Пошук");
    const add = page.getByRole("combobox", { name: "Нова мова" });
    await expect(add.getByRole("option", { name: "Українська" })).toHaveCount(0);
    await add.selectOption({ label: "Польська" });
    await page.getByRole("button", { name: "Додати мову", exact: true }).click();
    expect(await languageNames(page)).toEqual(["uk", "ru", "pl"]);
    await expect(add.getByRole("option", { name: "Польська" })).toHaveCount(0);
  });

  test("прибрати мову: решта лишається в порядку", async ({ page }) => {
    await open(page, "Пошук");
    await page.getByRole("button", { name: "Прибрати Українська", exact: true }).click();
    expect(await languageNames(page)).toEqual(["ru"]);
  });

  test("останню мову прибрати не можна: кнопка вимкнена, причина написана", async ({ page }) => {
    await open(page, "Пошук", { form: withSettings({ languages: ["uk"] }) });
    await expect(page.getByRole("button", { name: "Прибрати Українська", exact: true })).toBeDisabled();
    await expect(page.getByText("Хоча б одна мова має лишитися.", { exact: true })).toBeVisible();
    expect(await languageNames(page)).toEqual(["uk"]);
  });

  test("зміна порядку кнопками «Вище» і «Нижче»; перша не йде вище, остання — нижче", async ({ page }) => {
    await open(page, "Пошук", { form: withSettings({ languages: ["uk", "ru", "en"] }) });
    await expect(page.getByRole("button", { name: "Вище Українська", exact: true })).toBeDisabled();
    await expect(page.getByRole("button", { name: "Нижче Англійська", exact: true })).toBeDisabled();
    await page.getByRole("button", { name: "Нижче Українська", exact: true }).click();
    expect(await languageNames(page)).toEqual(["ru", "uk", "en"]);
    await page.getByRole("button", { name: "Вище Англійська", exact: true }).click();
    expect(await languageNames(page)).toEqual(["ru", "en", "uk"]);
  });

  test("зміна порядку перетягуванням", async ({ page }) => {
    await open(page, "Пошук", { form: withSettings({ languages: ["uk", "ru", "en"] }) });
    const items = languageList(page).getByRole("listitem");
    await items.nth(2).dragTo(items.nth(0));
    expect(await languageNames(page)).toEqual(["en", "uk", "ru"]);
    await items.nth(0).dragTo(items.nth(2));
    expect(await languageNames(page)).toEqual(["uk", "ru", "en"]);
  });

  test("зміна порядку клавіатурою: Enter на «Нижче» і фокус лишається на кнопці", async ({ page }) => {
    await open(page, "Пошук", { form: withSettings({ languages: ["uk", "ru", "en"] }) });
    const down = page.getByRole("button", { name: "Нижче Українська", exact: true });
    await down.focus();
    await page.keyboard.press("Enter");
    expect(await languageNames(page)).toEqual(["ru", "uk", "en"]);
    await expect(down).toBeFocused();
    await page.keyboard.press("Enter");
    expect(await languageNames(page)).toEqual(["ru", "en", "uk"]);
  });

  test("кнопки мов — значки з назвами, іконка прихована від скрінрідера", async ({ page }) => {
    await open(page, "Пошук");
    const buttons = languageList(page).getByRole("button");
    await expect(buttons).toHaveCount(6);
    for (const button of await buttons.all()) {
      await expect(button).toHaveAccessibleName(/^(Вище|Нижче|Прибрати) /);
      await expect(button.locator("svg")).toHaveAttribute("aria-hidden", "true");
    }
  });
});

test("пошук: мінімальна якість — клавіші 720p, 1080p і 4K, екранки — перемикач", async ({ page }) => {
  await open(page, "Пошук", { form: withSettings({ min_quality: "720p", screeners: true }) });
  const quality = page.getByRole("group", { name: "Найнижча якість", exact: true });
  expect(await quality.getByRole("button").allTextContents()).toEqual(["720p", "1080p", "4K"]);
  await expect(quality.getByRole("button", { name: "720p", exact: true })).toHaveAttribute("aria-pressed", "true");
  const screeners = page.getByRole("switch", { name: "Шукати екранки" });
  await expect(screeners).toBeChecked();
  await screeners.click();
  await expect(screeners).not.toBeChecked();
});

test.describe("розклад", () => {
  const WAIT = "Лист очікування";
  const SERIES = "Нові серії";

  test("часи листа й серій окремо, у форматі 24 год, часовий пояс вибраний", async ({ page }) => {
    await open(page, "Розклад", { form: withSettings({ timezone: "Europe/Warsaw", series_times: ["08:00", "21:15"] }) });
    expect(await timeValues(page, WAIT)).toEqual(["09:00", "18:00"]);
    expect(await timeValues(page, SERIES)).toEqual(["08:00", "21:15"]);
    await expect(page.getByRole("combobox", { name: "Часовий пояс" })).toHaveValue("Europe/Warsaw");
  });

  test("часовий пояс, якого нема в короткому переліку, лишається вибраним", async ({ page }) => {
    await open(page, "Розклад", { form: withSettings({ timezone: "Asia/Tokyo" }) });
    await expect(page.getByRole("combobox", { name: "Часовий пояс" })).toHaveValue("Asia/Tokyo");
  });

  test("додати час: з'являється ще одне поле з вільним часом, їх може бути понад два", async ({ page }) => {
    await open(page, "Розклад");
    await page.getByRole("button", { name: `Додати час, ${WAIT}`, exact: true }).click();
    expect(await timeValues(page, WAIT)).toEqual(["09:00", "18:00", "12:00"]);
    await page.getByRole("button", { name: `Додати час, ${WAIT}`, exact: true }).click();
    expect(await timeValues(page, WAIT)).toEqual(["09:00", "18:00", "12:00", "13:00"]);
    expect(await timeValues(page, SERIES)).toEqual(["08:00", "21:15"]);
  });

  test("змінити час: поле з назвою «група · час N»", async ({ page }) => {
    await open(page, "Розклад");
    await page.getByRole("textbox", { name: `${SERIES} · час 2` }).fill("22:45");
    expect(await timeValues(page, SERIES)).toEqual(["08:00", "22:45"]);
  });

  test("прибрати час: решта лишається", async ({ page }) => {
    await open(page, "Розклад");
    await page.getByRole("button", { name: `Прибрати ${WAIT} · час 1`, exact: true }).click();
    expect(await timeValues(page, WAIT)).toEqual(["18:00"]);
  });

  test("хоча б один час лишається: останній прибрати не можна", async ({ page }) => {
    await open(page, "Розклад", { form: withSettings({ wait_times: ["09:00"] }) });
    await expect(page.getByRole("button", { name: `Прибрати ${WAIT} · час 1`, exact: true })).toBeDisabled();
    await expect(page.getByText("Хоча б один час має лишитися.", { exact: true })).toHaveCount(1);
    await expect(page.getByRole("button", { name: `Прибрати ${SERIES} · час 1`, exact: true })).toBeEnabled();
  });

  test("збережено три й більше часів → усі видно й нічого не губиться", async ({ page }) => {
    await open(page, "Розклад", { form: withSettings({ wait_times: ["06:00", "12:00", "18:00", "23:30"] }) });
    expect(await timeValues(page, WAIT)).toEqual(["06:00", "12:00", "18:00", "23:30"]);
  });

  for (const [value, why] of [["7:30 PM", "12-годинний запис"], ["24:00", "година поза 00–23"], ["18:60", "хвилини поза 00–59"], ["", "порожній час"], ["18-30", "не ГГ:ХХ"]] as const) {
    test(`час «${value}» (${why}) → пояснення про формат 24 год біля поля`, async ({ page }) => {
      await open(page, "Розклад");
      await page.getByRole("textbox", { name: `${WAIT} · час 1` }).fill(value);
      await expect(page.getByRole("textbox", { name: `${WAIT} · час 1` })).toHaveAccessibleDescription("Вкажіть час у форматі ГГ:ХХ, 24 години, наприклад 18:30.");
    });
  }

  test("однакові часи в одній групі → пояснення, у різних групах однаковий час можна", async ({ page }) => {
    await open(page, "Розклад", { form: withSettings({ series_times: ["09:00", "21:15"] }) });
    await expect(page.getByRole("alert")).toHaveCount(0);
    await page.getByRole("textbox", { name: `${WAIT} · час 2` }).fill("09:00");
    await expect(page.getByRole("textbox", { name: `${WAIT} · час 2` })).toHaveAccessibleDescription("Часи не мають повторюватися.");
    await expect(page.getByRole("textbox", { name: `${SERIES} · час 1` })).not.toHaveAttribute("aria-invalid");
  });
});

test.describe("трекери", () => {
  const trackerSwitch = (page: Page, name: string) => page.getByRole("switch", { name, exact: true });

  test("кожен трекер — перемикач: вимкнений у slate вимкнений, решта ввімкнені", async ({ page }) => {
    await open(page, "Трекери");
    await expect(trackerSwitch(page, "Rutracker")).not.toBeChecked();
    await expect(trackerSwitch(page, "Toloka")).toBeChecked();
    await expect(trackerSwitch(page, "Кінохвиля")).toBeChecked();
  });

  test("увімкнути й вимкнути трекер", async ({ page }) => {
    await open(page, "Трекери");
    await trackerSwitch(page, "Rutracker").click();
    await expect(trackerSwitch(page, "Rutracker")).toBeChecked();
    await trackerSwitch(page, "Toloka").click();
    await expect(trackerSwitch(page, "Toloka")).not.toBeChecked();
  });

  test("додавання й вхід — кнопки, що відкривають Prowlarr, каталогу й паролів у slate нема", async ({ page, context }) => {
    const url = "http://prowlarr.test:8092/";
    await trackTabs(page);
    const visits = await mockServicePage(context, url);
    await mockAccess(page, "/board/prowlarr/access", url);
    await open(page, "Трекери");
    for (const name of ["Додати трекер", "Вхід у трекер"]) {
      const popup = page.waitForEvent("popup");
      await page.getByRole("button", { name, exact: true }).click();
      const tab = await popup;
      await expect(tab).toHaveURL(url);
      await tab.close();
    }
    expect(visits.length).toBeGreaterThanOrEqual(2);
    await expect(page.getByRole("textbox")).toHaveCount(0);
    await expect(page.getByLabel(/пароль|torznab/i)).toHaveCount(0);
  });

  test("slate не може увійти в Prowlarr → замість кнопок команда з сервера", async ({ page }) => {
    await open(page, "Трекери", { patch: { prowlarr: { available: false, command: "slate prowlarr" } } });
    await expect(page.getByText("slate prowlarr", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Додати трекер", exact: true })).toHaveCount(0);
    await expect(trackerSwitch(page, "Toloka")).toBeVisible();
  });

  test("Prowlarr не відповідає → трекери змінити не можна, інші розділи можна", async ({ page }) => {
    await open(page, "Трекери", { form: withSettings({}, null), patch: { statuses: withStatus("prowlarr", { state: "down", label: "не відповідає", advice: "Перевірте Prowlarr" }) } });
    await expect(page.getByText("Prowlarr не відповідає: трекери змінити не можна.", { exact: true })).toBeVisible();
    await expect(page.getByRole("switch")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Додати трекер", exact: true })).toBeDisabled();
    await expect(page.getByRole("button", { name: "Вхід у трекер", exact: true })).toBeDisabled();
    await sectionIndex(page).getByRole("button", { name: "Завантаження", exact: true }).click();
    const limit = page.getByRole("textbox", { name: "Ліміт скачувань, ГБ" });
    await limit.fill("100");
    await expect(limit).toHaveValue("100");
    await expect(page.getByRole("button", { name: "Зберегти", exact: true })).toBeEnabled();
  });
});

test("завантаження: ліміт місця — з чинним значенням і порадою про менший ліміт", async ({ page }) => {
  await open(page, "Завантаження");
  await expect(page.getByRole("textbox", { name: "Ліміт скачувань, ГБ" })).toHaveValue("70");
  await expect(page.getByText("Менший ліміт нічого не видаляє: нові скачування чекають, поки місця стане.", { exact: true })).toBeVisible();
});

test.describe("відтворення", () => {
  test("бітрейт, Dolby Vision, ремукс і перетворення — з чинними значеннями", async ({ page }) => {
    await open(page, "Відтворення", { form: withSettings({ tv_dolby_vision: false, tv_max_mbps: 80, remux: true, remux_dv: true }) });
    await expect(page.getByRole("textbox", { name: "Найбільший бітрейт телевізора, Мбіт/с" })).toHaveValue("80");
    await expect(page.getByRole("switch", { name: "Телевізор показує Dolby Vision" })).not.toBeChecked();
    await expect(page.getByRole("switch", { name: "Автоматичний ремукс після скачування" })).toBeChecked();
    await expect(page.getByRole("switch", { name: "Перетворювати Dolby Vision P7 на P8.1" })).toBeChecked();
  });

  test("ремукс вимкнено → перетворення недоступне й знято, з ремуксом знову доступне", async ({ page }) => {
    await open(page, "Відтворення", { form: withSettings({ remux: true, remux_dv: true }) });
    const dv = page.getByRole("switch", { name: "Перетворювати Dolby Vision P7 на P8.1" });
    await page.getByRole("switch", { name: "Автоматичний ремукс після скачування" }).click();
    await expect(dv).toBeDisabled();
    await expect(dv).not.toBeChecked();
    await page.getByRole("switch", { name: "Автоматичний ремукс після скачування" }).click();
    await expect(dv).toBeEnabled();
  });

  test("ремукс уже вимкнено → перетворення недоступне з початку", async ({ page }) => {
    await open(page, "Відтворення", { form: withSettings({ remux: false, remux_dv: false }) });
    await expect(page.getByRole("switch", { name: "Перетворювати Dolby Vision P7 на P8.1" })).toBeDisabled();
  });
});

test.describe("сервіси", () => {
  test("показує версію slate", async ({ page }) => {
    await open(page, "Сервіси");
    await expect(fact(page, "Версія slate")).toHaveText("1.4.2");
  });

  test("Telegram підключено → стан, назва групи й бота", async ({ page }) => {
    await open(page, "Сервіси");
    const telegram = page.getByRole("region", { name: "Telegram", exact: true });
    await expect(telegram).toContainText("працює");
    await expect(fact(page, "Група")).toHaveText("Кіно на двох");
    await expect(fact(page, "Бот")).toHaveText("Кадрик · @kadr_bot");
  });

  test("Telegram не підключено → стан і команда slate setup telegram", async ({ page }) => {
    await open(page, "Сервіси", {
      patch: {
        telegram: { connected: false, group: null, bot: null, command: "slate setup telegram" },
        statuses: withStatus("telegram", { state: "not_configured", label: "не налаштовано", advice: "Виконайте на сервері: slate setup telegram" }),
      },
    });
    const telegram = page.getByRole("region", { name: "Telegram", exact: true });
    await expect(telegram).toContainText("не налаштовано");
    await expect(telegram.getByText("slate setup telegram")).toBeVisible();
    await expect(fact(page, "Група")).toHaveCount(0);
  });

  test("Telegram підключено, але не відповідає → «невідомо» замість назв, збій названо", async ({ page }) => {
    await open(page, "Сервіси", {
      patch: {
        telegram: { connected: true, group: null, bot: null, command: null },
        statuses: withStatus("telegram", { state: "down", label: "не відповідає", advice: "Перевірте мережу сервера" }),
        problems: [{ service: "Telegram", text: "Telegram не відповідає: назв групи й бота нема" }],
      },
    });
    const telegram = page.getByRole("region", { name: "Telegram", exact: true });
    await expect(telegram).toContainText("не відповідає");
    await expect(telegram).toContainText("Telegram не відповідає: назв групи й бота нема");
    await expect(fact(page, "Група")).toHaveText("невідомо");
    await expect(fact(page, "Бот")).toHaveText("невідомо");
  });

  test("Jellyfin і TorrServer — посилання з описом у новій вкладці, інших посилань нема", async ({ page, context }) => {
    const services = [
      { name: "Jellyfin", url: "http://jellyfin.test:8096/", about: "Дивитися фільми та серіали, вибирати озвучення й субтитри." },
      { name: "TorrServer", url: "http://torrserver.test:8090/", about: "Перевіряти активні стріми й підготовку відео до перегляду." },
    ];
    for (const service of services) await mockServicePage(context, service.url);
    const main = await open(page, "Сервіси");
    await expect(main.getByRole("link")).toHaveCount(2);
    for (const service of services) {
      const link = main.getByRole("link", { name: `${service.name} · відкрити в новій вкладці` });
      await expect(link).toHaveAttribute("href", service.url);
      await expect(link).toHaveAttribute("target", "_blank");
      await expect(link).toHaveAttribute("rel", /noopener/);
      await expect(link.getByText(service.about)).toBeVisible();
      const opened = context.waitForEvent("page");
      await link.click();
      const tab = await opened;
      await expect(tab).toHaveURL(service.url);
      expect(await tab.evaluate(() => window.opener === null)).toBe(true);
      await tab.close();
    }
    await expect(page).toHaveURL("/account");
  });

  test("Prowlarr і qBittorrent — кнопки з описом, не посилання з адресою", async ({ page }) => {
    const main = await open(page, "Сервіси");
    for (const name of ["Prowlarr", "qBittorrent"]) {
      await expect(main.getByRole("button", { name: `${name} · відкрити в новій вкладці` })).toBeVisible();
      await expect(main.getByRole("link", { name: new RegExp(name) })).toHaveCount(0);
    }
  });

  test("налаштування не прочиталися → пояснення й «Повторити», огляд доступний", async ({ page }) => {
    await openCabinet(page, { form: { reads: [{ status: 500, json: { code: "internal_error" } }] } });
    await page.getByRole("button", { name: "Налаштування", exact: true }).click();
    await expect(page.getByRole("alert")).toContainText("Не вдалося завантажити налаштування");
    await expect(page.getByRole("button", { name: "Повторити" })).toBeVisible();
    await page.getByRole("button", { name: "Огляд", exact: true }).click();
    await expect(page.getByRole("region", { name: "Jellyfin", exact: true })).toBeVisible();
  });
});
