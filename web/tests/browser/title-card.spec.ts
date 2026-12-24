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
const openHistory = (page: Page) => page.getByRole("tab", { name: "Історія" }).click();
const historyRows = (page: Page) => page.getByRole("table").getByRole("row");

test.describe("картка: шапка", () => {
  test("назва, рік, якість, мови аудіо й стан", async ({ page }) => {
    await open(page, cardOf({ available: true, downloading: 42, watched: true }));
    await expect(page.getByRole("heading", { level: 1, name: "Дюна" })).toBeVisible();
    await expect(exact(page, "2021")).toBeVisible();
    await expect(exact(page, "2160p")).toBeVisible();
    await expect(exact(page, "UA, EN")).toBeVisible();
    await expect(page.getByRole("img", { name: "Доступно" })).toBeVisible();
    await expect(page.getByRole("img", { name: "Скачується, 42%" })).toBeVisible();
    await expect(page.getByRole("img", { name: "Переглянуто" })).toBeVisible();
  });

  test("якість і мови невідомі → «невідомо», рік невідомий теж", async ({ page }) => {
    await open(page, cardOf({ year: null, releases: [bare()] }));
    await expect(exact(page, "Якість: невідомо")).toBeVisible();
    await expect(exact(page, "Мови аудіо: невідомо")).toBeVisible();
    await expect(exact(page, "Рік: невідомо")).toBeVisible();
  });

  test("постера нема → заглушка «Без постера»", async ({ page }) => {
    await open(page, cardOf({ poster: null }));
    await expect(page.getByRole("img", { name: "Без постера" })).toBeVisible();
  });

  test("недоступний TorrServer названо над даними", async ({ page }) => {
    await open(page, cardOf({ unavailable: ["torrserver"] }));
    await expect(page.getByText(/TorrServer не відповідає/)).toBeVisible();
  });
});

test.describe("картка: перемикач роздач", () => {
  const two = () =>
    cardOf({
      releases: [
        full({ id: "n", name: "Рік S02", tracker: "Toloka", hash: "n2", quality: "2160p" }),
        full({ id: "o", name: "Рік S01", tracker: "Rutracker", hash: "o1", quality: "1080p", seeders: 7 }),
      ],
    });
  const releases = (page: Page) => page.getByRole("group", { name: "Роздача", exact: true });

  test("одна роздача → перемикача нема", async ({ page }) => {
    await open(page, cardOf());
    await expect(row(page, "Трекер")).toHaveText("Toloka");
    await expect(releases(page)).toHaveCount(0);
  });

  test("кілька роздач → перемикач з усіма, вибрана перша", async ({ page }) => {
    await open(page, two());
    const buttons = releases(page).getByRole("button");
    await expect(buttons).toHaveText(["Рік S02", "Рік S01"]);
    await expect(buttons.nth(0)).toHaveAttribute("aria-pressed", "true");
    await expect(buttons.nth(1)).toHaveAttribute("aria-pressed", "false");
  });

  test("вибір іншої роздачі міняє дані файлу й якість у шапці", async ({ page }) => {
    await open(page, two());
    await expect(row(page, "Трекер")).toHaveText("Toloka");
    await expect(exact(page, "2160p")).toBeVisible();
    const second = releases(page).getByRole("button", { name: "Рік S01" });
    await second.click();
    await expect(row(page, "Трекер")).toHaveText("Rutracker");
    await expect(row(page, "Роздають")).toHaveText("7");
    await expect(exact(page, "1080p")).toBeVisible();
    await expect(second).toHaveAttribute("aria-pressed", "true");
  });
});

const ROWS = [
  "Відео",
  "HDR",
  "Бітрейт відео",
  "Аудіо",
  "Субтитри",
  "Тривалість",
  "Розмір",
  "Назва роздачі",
  "Трекер",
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
  test("вкладки «Нотатка», «Файл» та «Історія»", async ({ page }) => {
    await open(page, cardOf());
    await expect(page.getByRole("tab")).toHaveText(["Нотатка", "Файл", "Історія"]);
    await expect(page.getByRole("tab", { name: "Файл" })).toHaveAttribute("aria-selected", "true");
  });

  test("відео, HDR, бітрейт, тривалість і розмір", async ({ page }) => {
    await open(page, cardOf());
    await expect(row(page, "Відео")).toHaveText("hevc · 3840×2160 · 23,976 к/с");
    await expect(row(page, "HDR")).toHaveText("HDR10");
    await expect(row(page, "Бітрейт відео")).toHaveText("45 Мбіт/с");
    await expect(row(page, "Тривалість")).toHaveText("2:35:00");
    await expect(row(page, "Розмір")).toHaveText("54 ГБ");
  });

  test("усі аудіодоріжки, Atmos і DTS:X названо", async ({ page }) => {
    await open(page, cardOf());
    await expect(row(page, "Аудіо").getByRole("listitem")).toHaveText([
      "UA · ac3 · 6 кан. · 640 кбіт/с",
      "EN · truehd · 8 кан. · Dolby Atmos",
      "DE · dts · 8 кан. · DTS:X",
    ]);
  });

  test("субтитри списком", async ({ page }) => {
    await open(page, cardOf());
    await expect(row(page, "Субтитри").getByRole("listitem")).toHaveText(["UA · srt"]);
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
    for (const label of ROWS) await expect(row(page, label), label).toHaveText("невідомо");
  });

  test("порожній перелік доріжок → «немає», а не «невідомо»", async ({ page }) => {
    await open(page, cardOf({ releases: [full({ subtitles: [], audio: [] })] }));
    await expect(row(page, "Субтитри")).toHaveText("немає");
    await expect(row(page, "Аудіо")).toHaveText("немає");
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

  test("лише переглянуто: роздач нема → «Роздач немає»", async ({ page }) => {
    await open(page, cardOf({ origin: "watched", releases: [], history: [], available: false, watched: true }));
    await expect(exact(page, "Роздач немає")).toBeVisible();
    await expect(exact(page, "Мови аудіо: невідомо")).toBeVisible();
  });
});

test.describe("картка: вкладка «Історія»", () => {
  test("дата, автор, канал і спосіб кожного додавання, новіші першими як у відповіді", async ({ page }) => {
    await open(
      page,
      cardOf({
        history: [
          { at: "2026-01-03T12:00:00Z", who: "Влад", channel: "board", method: "download" },
          { at: "2026-01-01T12:00:00Z", who: "Олена", channel: "telegram", method: "stream" },
        ],
      }),
    );
    await openHistory(page);
    const rows = historyRows(page);
    // Перший рядок — заголовки стовпців.
    await expect(rows).toHaveCount(3);
    await expect(rows.nth(1).getByRole("cell")).toHaveText([/^03\.01\.2026 \d\d:\d\d$/, "Влад", "Веб-борда", "Скачування"]);
    await expect(rows.nth(2).getByRole("cell")).toHaveText([/^01\.01\.2026 \d\d:\d\d$/, "Олена", "Telegram", "Стрім"]);
  });

  test("канал старого запису, якого вже нема (notificator) → «Чат»", async ({ page }) => {
    await open(page, cardOf({ history: [{ at: "2026-01-01T12:00:00Z", who: "Олена", channel: "notificator", method: "stream" }] }));
    await openHistory(page);
    await expect(historyRows(page).nth(1).getByRole("cell").nth(2)).toHaveText("Чат");
  });

  test("автор чи канал невідомі → «невідомо»", async ({ page }) => {
    await open(page, cardOf({ history: [{ at: "2026-01-01T12:00:00Z", who: null, channel: null, method: "stream" }] }));
    await openHistory(page);
    const cells = historyRows(page).nth(1).getByRole("cell");
    await expect(cells.nth(1)).toHaveText("невідомо");
    await expect(cells.nth(2)).toHaveText("невідомо");
  });

  test("додано поза slate → історія каже про це", async ({ page }) => {
    await open(page, cardOf({ origin: "outside", history: [] }));
    await openHistory(page);
    await expect(exact(page, "Додано поза slate: історії додавань нема.")).toBeVisible();
    await expect(page.getByRole("table")).toHaveCount(0);
  });

  test("лише переглянуто → історія каже про це", async ({ page }) => {
    await open(page, cardOf({ origin: "watched", releases: [], history: [] }));
    await openHistory(page);
    await expect(exact(page, "Лише переглянуто: тайтл не додавали через slate.")).toBeVisible();
  });
});
