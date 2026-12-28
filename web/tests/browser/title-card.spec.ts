import type { Page } from "@playwright/test";

import type { TitleCard } from "../../src/title/types";
import { expect, test } from "./support/test";
import { bare, cardOf, full, openTitle } from "./support/title";

// Першою відкривається «Нотатка»; ці тести дивляться на дані файлу.
async function open(page: Page, card: TitleCard): Promise<void> {
  await openTitle(page, card);
  await page.getByRole("tab", { name: "Файл" }).click();
}

// Значення рядка вкладки «Файл» за підписом.
const row = (page: Page, label: string) => page.locator(`dt:text-is("${label}") + dd`);

const exact = (page: Page, text: string) => page.getByText(text, { exact: true });
const more = (page: Page) => page.locator("details", { has: page.getByText("Докладніше", { exact: true }) });

test.describe("картка: дані тайтла", () => {
  test("тип, рік, жанр, тривалість, назва й опис", async ({ page }) => {
    await openTitle(page, cardOf());
    await expect(page.getByRole("heading", { level: 1, name: "Дюна" })).toBeVisible();
    await expect(exact(page, "Фільм")).toBeVisible();
    await expect(exact(page, "2021")).toBeVisible();
    await expect(exact(page, "Science Fiction, Adventure")).toBeVisible();
    await expect(exact(page, "2 год 35 хв")).toBeVisible();
    await expect(exact(page, "Юний Пол Атрід їде на пустельну планету Арракіс.")).toBeVisible();
  });

  test("серіал → тип «Серіал», тривалості нема", async ({ page }) => {
    await openTitle(page, cardOf({ kind: "tv", runtime_min: null, seasons: 3 }));
    await expect(exact(page, "Серіал")).toBeVisible();
    await expect(page.getByText(/Тривалість/)).toHaveCount(0);
  });

  test("тривалість: година без хвилин і менше години", async ({ page }) => {
    await openTitle(page, cardOf({ runtime_min: 120 }));
    await expect(exact(page, "2 год")).toBeVisible();
  });

  test("рік, жанр, тривалість і опис невідомі → «невідомо», а не порожнечу", async ({ page }) => {
    await openTitle(page, cardOf({ year: null, genres: null, runtime_min: null, overview: null }));
    await expect(exact(page, "Рік: невідомо")).toBeVisible();
    await expect(exact(page, "Жанр: невідомо")).toBeVisible();
    await expect(exact(page, "Тривалість: невідомо")).toBeVisible();
    await expect(exact(page, "Опису нема")).toBeVisible();
  });

  test("стан: доступно, скачується, переглянуто", async ({ page }) => {
    await openTitle(page, cardOf({ available: true, downloading: 42, watched: true }));
    await expect(page.getByRole("img", { name: "Доступно" })).toBeVisible();
    await expect(page.getByRole("img", { name: "Скачується, 42%" })).toBeVisible();
    await expect(page.getByRole("img", { name: "Переглянуто" })).toBeVisible();
  });

  test("«esc» видно на кнопці закриття, яка має назву", async ({ page }) => {
    await openTitle(page, cardOf());
    const close = page.getByRole("button", { name: "Закрити", exact: true });
    await expect(close).toContainText("esc");
  });

  test("постера нема → заглушка «Без постера»", async ({ page }) => {
    await openTitle(page, cardOf({ poster: null }));
    await expect(page.getByRole("img", { name: "Без постера" })).toBeVisible();
  });

  test("недоступний TorrServer названо над даними", async ({ page }) => {
    await openTitle(page, cardOf({ unavailable: ["torrserver"] }));
    await expect(page.getByText(/TorrServer не відповідає/)).toBeVisible();
  });

  test("вкладки «Нотатка», «Файл» та «Історія»", async ({ page }) => {
    await openTitle(page, cardOf());
    await expect(page.getByRole("tab")).toHaveText(["Нотатка", "Файл", "Історія"]);
    await expect(page.getByRole("tab", { name: "Нотатка" })).toHaveAttribute("aria-selected", "true");
  });
});

// Рядки, що видно одразу, і рядки під «Докладніше».
const MAIN = ["Якість", "Джерело й розмір", "Відео", "Динамічний діапазон", "Аудіодоріжки", "Субтитри", "Тривалість"];
const DETAILS = [
  "Відеокодек",
  "Роздільність",
  "Частота кадрів",
  "Бітрейт відео",
  "Аудіо",
  "Формат субтитрів",
  "Назва роздачі",
  "Трекер",
  "Хеш",
  "Роздають",
  "Качають",
  "Порада",
  "Перевірка",
  "Пікова швидкість",
  "Середня швидкість",
  "Скачування тривало",
  "Скачування завершено",
  "Ремукс",
];

test.describe("картка: вкладка «Файл»", () => {
  test("головне одразу: якість, джерело й розмір, відео, діапазон, звук, субтитри, тривалість", async ({ page }) => {
    await open(page, cardOf());
    await expect(row(page, "Якість")).toHaveText("2160p");
    await expect(row(page, "Джерело й розмір")).toHaveText("Toloka · 54 ГБ");
    await expect(row(page, "Відео")).toHaveText("hevc · 3840×2160");
    await expect(row(page, "Динамічний діапазон")).toHaveText("HDR10");
    await expect(row(page, "Аудіодоріжки")).toHaveText("UA, EN, DE");
    await expect(row(page, "Субтитри")).toHaveText("UA");
    await expect(row(page, "Тривалість")).toHaveText("2:35:00");
    for (const label of MAIN) await expect(row(page, label), label).toBeVisible();
  });

  test("решта схована під «Докладніше», доки його не відкрити", async ({ page }) => {
    await open(page, cardOf());
    await expect(more(page)).toHaveCount(1);
    await expect(more(page)).not.toHaveAttribute("open", "");
    await expect(row(page, "Трекер")).toBeHidden();
    await expect(row(page, "Хеш")).toBeHidden();
    await page.getByText("Докладніше", { exact: true }).click();
    await expect(row(page, "Трекер")).toBeVisible();
    await expect(row(page, "Хеш")).toBeVisible();
  });

  test("головне не лежить під «Докладніше»", async ({ page }) => {
    await open(page, cardOf());
    for (const label of MAIN) await expect(more(page).locator(`dt:text-is("${label}")`), label).toHaveCount(0);
    for (const label of DETAILS) await expect(more(page).locator(`dt:text-is("${label}")`), label).toHaveCount(1);
  });

  test("відео докладно: кодек, роздільність, частота кадрів, бітрейт", async ({ page }) => {
    await open(page, cardOf());
    await expect(row(page, "Відеокодек")).toHaveText("hevc");
    await expect(row(page, "Роздільність")).toHaveText("3840×2160");
    await expect(row(page, "Частота кадрів")).toHaveText("23,976 к/с");
    await expect(row(page, "Бітрейт відео")).toHaveText("45 Мбіт/с");
  });

  test("усі аудіодоріжки з кодеком і каналами, Atmos і DTS:X названо", async ({ page }) => {
    await open(page, cardOf());
    await page.getByText("Докладніше", { exact: true }).click();
    await expect(row(page, "Аудіо").getByRole("listitem")).toHaveText([
      "UA · ac3 · 6 кан. · 640 кбіт/с",
      "EN · truehd · 8 кан. · Dolby Atmos",
      "DE · dts · 8 кан. · DTS:X",
    ]);
  });

  test("формат субтитрів списком", async ({ page }) => {
    await open(page, cardOf());
    await page.getByText("Докладніше", { exact: true }).click();
    await expect(row(page, "Формат субтитрів").getByRole("listitem")).toHaveText(["UA · srt"]);
  });

  test("роздача: назва, трекер, хеш, хто роздає й качає, порада, перевірка", async ({ page }) => {
    await open(page, cardOf());
    await expect(row(page, "Назва роздачі")).toHaveText("Dune.2021.2160p.UHD.BluRay");
    await expect(row(page, "Трекер")).toHaveText("Toloka");
    await expect(row(page, "Хеш")).toHaveText("aa11");
    await expect(row(page, "Роздають")).toHaveText("12");
    await expect(row(page, "Качають")).toHaveText("3");
    await expect(row(page, "Порада")).toHaveText("брати");
    await expect(row(page, "Перевірка")).toHaveText("файл у порядку");
  });

  test("швидкості, час скачування й ремукс", async ({ page }) => {
    await open(page, cardOf());
    await expect(row(page, "Пікова швидкість")).toHaveText("41,5 Мбіт/с");
    await expect(row(page, "Середня швидкість")).toHaveText("35,2 Мбіт/с");
    await expect(row(page, "Скачування тривало")).toHaveText("1:30:00");
    await expect(row(page, "Скачування завершено")).toHaveText("так");
    await expect(row(page, "Ремукс")).toHaveText("не потрібен");
  });

  test("невідомі дані → «невідомо», а не нуль", async ({ page }) => {
    await open(page, cardOf({ releases: [bare()] }));
    for (const label of [...MAIN, ...DETAILS]) {
      if (label === "Хеш") continue; // хеш завжди відомий
      await expect(row(page, label), label).toHaveText(/невідомо/);
    }
  });

  test("порожній перелік доріжок → «немає», а не «невідомо»", async ({ page }) => {
    await open(page, cardOf({ releases: [full({ subtitles: [], audio: [] })] }));
    await expect(row(page, "Субтитри")).toHaveText("немає");
    await expect(row(page, "Аудіодоріжки")).toHaveText("немає");
    await expect(row(page, "Аудіо")).toHaveText("немає");
    await expect(row(page, "Формат субтитрів")).toHaveText("немає");
  });

  test("нуль, який справді виміряно, лишається нулем", async ({ page }) => {
    await open(page, cardOf({ releases: [full({ seeders: 0, leechers: 0 })] }));
    await expect(row(page, "Роздають")).toHaveText("0");
    await expect(row(page, "Качають")).toHaveText("0");
  });

  test("скачування не завершено → «ні»", async ({ page }) => {
    await open(page, cardOf({ releases: [full({ download_complete: false })] }));
    await expect(row(page, "Скачування завершено")).toContainText("ні");
  });

  test("файл показує активну версію, а не заміщену", async ({ page }) => {
    const replaced = full({ id: "o", name: "Рік S01", hash: "o1", quality: "1080p", tracker: "Rutracker", replaced: true });
    await open(page, cardOf({ releases: [replaced, full({ id: "n", name: "Рік S02", hash: "n2", quality: "2160p", tracker: "Toloka" })] }));
    await expect(row(page, "Якість")).toHaveText("2160p");
    await expect(row(page, "Трекер")).toHaveText("Toloka");
  });

  test("лише переглянуто: роздач нема → «Роздач немає»", async ({ page }) => {
    await open(page, cardOf({ origin: "watched", releases: [], history: [], available: false, watched: true }));
    await expect(exact(page, "Роздач немає")).toBeVisible();
  });
});
