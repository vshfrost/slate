import type { Page } from "@playwright/test";

import type { HistoryRelease, PlayGroup, TitleCard } from "../../src/title/types";
import { spyWrites } from "./support/page";
import { expect, test } from "./support/test";
import { cardOf, full, openTitle } from "./support/title";

const exact = (page: Page, text: string) => page.getByText(text, { exact: true });
const historyRows = (page: Page) => page.getByRole("table", { name: "Додавання" }).getByRole("row");
const versions = (page: Page) => page.getByRole("group", { name: "Версія перегляду", exact: true });
const views = (page: Page) => page.getByRole("list", { name: "Перегляди" }).getByRole("listitem");

async function open(page: Page, card: TitleCard): Promise<void> {
  await openTitle(page, card);
  await page.getByRole("tab", { name: "Історія" }).click();
}

const version = (hash: string, name: string, quality: string, replaced: boolean, method: "stream" | "download" = "stream") => ({ hash, name, quality, method, replaced });
const view = (at: string) => ({ at, season: null, episode: null });

const NEW: PlayGroup = { version: version("n2", "Рік S02", "2160p", false), views: [view("2026-01-05T20:00:00Z"), view("2026-01-04T20:00:00Z")] };
const OLD: PlayGroup = { version: version("o1", "Рік S01", "1080p", true, "download"), views: [view("2026-01-02T20:00:00Z")] };
const UNKNOWN: PlayGroup = { version: null, views: [view("2025-12-20T20:00:00Z")] };

test.describe("картка: «Історія» — додавання", () => {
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
    const rows = historyRows(page);
    // Перший рядок — заголовки стовпців.
    await expect(rows).toHaveCount(3);
    await expect(rows.nth(1).getByRole("cell")).toHaveText([/^03\.01\.2026 \d\d:\d\d$/, "Влад", "Веб-борда", "Скачування"]);
    await expect(rows.nth(2).getByRole("cell")).toHaveText([/^01\.01\.2026 \d\d:\d\d$/, "Олена", "Telegram", "Стрім"]);
  });

  test("канал старого запису, якого вже нема (notificator) → «Чат»", async ({ page }) => {
    await open(page, cardOf({ history: [{ at: "2026-01-01T12:00:00Z", who: "Олена", channel: "notificator", method: "stream" }] }));
    await expect(historyRows(page).nth(1).getByRole("cell").nth(2)).toHaveText("Чат");
  });

  test("автор чи канал невідомі → «невідомо»", async ({ page }) => {
    await open(page, cardOf({ history: [{ at: "2026-01-01T12:00:00Z", who: null, channel: null, method: "stream" }] }));
    const cells = historyRows(page).nth(1).getByRole("cell");
    await expect(cells.nth(1)).toHaveText("невідомо");
    await expect(cells.nth(2)).toHaveText("невідомо");
  });

  test("додано поза slate → історія каже про це", async ({ page }) => {
    await open(page, cardOf({ origin: "outside", history: [] }));
    await expect(exact(page, "Додано поза slate: історії додавань нема.")).toBeVisible();
    await expect(page.getByRole("table")).toHaveCount(0);
  });

  test("лише переглянуто → історія каже про це", async ({ page }) => {
    await open(page, cardOf({ origin: "watched", releases: [], history: [] }));
    await expect(exact(page, "Лише переглянуто: тайтл не додавали через slate.")).toBeVisible();
  });
});

const LONG = `Дюна.Частина.Перша.Dune.Part.One.2021.${"2160p.UHD.BluRay.REMUX.HDR.DV.TrueHD.Atmos.".repeat(3)}mkv`;

const release = (patch: Partial<HistoryRelease> = {}): HistoryRelease => ({
  name: "Dune.2021.2160p.UHD.BluRay",
  quality: "2160p",
  size: 58_000_000_000,
  tracker: "Toloka",
  seeders: 12,
  audio_languages: ["UA", "EN"],
  ...patch,
});

const added = (of?: HistoryRelease | null) => ({ at: "2026-01-01T12:00:00Z", who: "Олена", channel: "board", method: "stream" as const, release: of });

// Кожне додавання — своя група рядків таблиці: сам запис і його роздача.
const additions = (page: Page) => page.getByRole("table", { name: "Додавання" }).locator("tbody");

test.describe("картка: «Історія» — роздача кожного додавання", () => {
  test("назва на трекері, якість, розмір, трекер, сіди й мови біля свого додавання", async ({ page }) => {
    const second = release({ name: "Dune.2021.1080p.WEB-DL", quality: "1080p", size: 9_000_000_000, tracker: "Мазепа", seeders: 0, audio_languages: ["EN"] });
    await open(page, cardOf({ history: [added(release()), added(second)] }));
    const items = additions(page);
    await expect(items).toHaveCount(2);
    await expect(items.nth(0)).toContainText("Dune.2021.2160p.UHD.BluRay");
    await expect(items.nth(0)).toContainText("2160p · 54 ГБ · Toloka · сіди: 12 · мови: UA, EN");
    await expect(items.nth(1)).toContainText("Dune.2021.1080p.WEB-DL");
    await expect(items.nth(1)).toContainText("1080p · 8,4 ГБ · Мазепа · сіди: 0 · мови: EN");
  });

  test("невідомі дані не показуються: ні порожніх місць, ні «null»", async ({ page }) => {
    const partial = release({ name: null, size: null, seeders: null, audio_languages: null });
    await open(page, cardOf({ history: [added(partial)] }));
    const rows = historyRows(page);
    await expect(rows).toHaveCount(3);
    await expect(rows.nth(2)).toHaveText("2160p · Toloka");
  });

  test("про роздачу не відомо нічого → запис без додаткового рядка", async ({ page }) => {
    await open(page, cardOf({ history: [added(release()), added(null)] }));
    await expect(historyRows(page)).toHaveCount(4);
    await expect(additions(page).nth(1).getByRole("row")).toHaveCount(1);
  });

  for (const size of [{ width: 375, height: 812 }, { width: 1440, height: 900 }]) {
    test(`${String(size.width)} px: довга назва переноситься, горизонтального прокручування нема`, async ({ page }) => {
      await page.setViewportSize(size);
      await open(page, cardOf({ history: [added(release({ name: LONG }))] }));
      const name = page.getByText(LONG, { exact: true });
      await expect(name).toBeVisible();
      const overflow = await page.evaluate(() =>
        [document.documentElement, ...document.querySelectorAll(".title-card, .title-tabs")].map((e) => e.scrollWidth - e.clientWidth),
      );
      for (const extra of overflow) expect(extra).toBeLessThanOrEqual(0);
      const box = await name.boundingBox();
      expect((box?.x ?? 0) + (box?.width ?? 0)).toBeLessThanOrEqual(size.width);
      expect(await name.evaluate((e) => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(0);
    });
  }
});

test.describe("картка: «Історія» — перегляди за версіями", () => {
  test("кожна версія — кнопка перемикача, найновіша вибрана, показано її перегляди", async ({ page }) => {
    await open(page, cardOf({ plays: [NEW, OLD] }));
    const buttons = versions(page).getByRole("button");
    await expect(buttons).toHaveText(["Рік S02 · 2160p", "Рік S01 · 1080p"]);
    await expect(buttons.nth(0)).toHaveAttribute("aria-pressed", "true");
    await expect(buttons.nth(1)).toHaveAttribute("aria-pressed", "false");
    await expect(views(page)).toHaveText([/^05\.01\.2026 \d\d:\d\d$/, /^04\.01\.2026 \d\d:\d\d$/]);
  });

  test("інша версія → її перегляди замість попередніх", async ({ page }) => {
    await open(page, cardOf({ plays: [NEW, OLD] }));
    await versions(page).getByRole("button", { name: "Рік S01 · 1080p", exact: true }).click();
    await expect(views(page)).toHaveText([/^02\.01\.2026 \d\d:\d\d$/]);
    await expect(versions(page).getByRole("button", { name: "Рік S01 · 1080p", exact: true })).toHaveAttribute("aria-pressed", "true");
  });

  test("версія невідома → названа «Версія невідома», її перегляди теж показані", async ({ page }) => {
    await open(page, cardOf({ plays: [NEW, UNKNOWN] }));
    const unknown = versions(page).getByRole("button", { name: "Версія невідома", exact: true });
    await expect(unknown).toBeVisible();
    await unknown.click();
    await expect(views(page)).toHaveText([/^20\.12\.2025 \d\d:\d\d$/]);
  });

  test("єдина група з невідомою версією теж має перемикач", async ({ page }) => {
    await open(page, cardOf({ plays: [UNKNOWN] }));
    await expect(versions(page).getByRole("button")).toHaveText(["Версія невідома"]);
  });

  test("версія на телевізорі й замінена названі різно", async ({ page }) => {
    await open(page, cardOf({ plays: [NEW, OLD] }));
    await expect(exact(page, "Зараз на телевізорі")).toBeVisible();
    await versions(page).getByRole("button", { name: "Рік S01 · 1080p", exact: true }).click();
    await expect(exact(page, "Замінена: на телевізорі її нема")).toBeVisible();
    await expect(exact(page, "Зараз на телевізорі")).toHaveCount(0);
  });

  test("переглядів не було → так і сказано, перемикача нема", async ({ page }) => {
    await open(page, cardOf({ plays: [] }));
    await expect(exact(page, "Переглядів ще не було")).toBeVisible();
    await expect(versions(page)).toHaveCount(0);
  });

  test("серіал: перегляд називає сезон і серію", async ({ page }) => {
    const group: PlayGroup = { version: version("n2", "Рік S02", "2160p", false), views: [{ at: "2026-01-05T20:00:00Z", season: 2, episode: 4 }] };
    await open(page, cardOf({ kind: "tv", plays: [group] }));
    await expect(views(page)).toHaveText([/сезон 2, серія 4/]);
  });
});

test.describe("картка: перемикач в «Історії» не міняє версію на телевізорі", () => {
  test("вибір старої версії: жодного запису, «Відтворити» й «Файл» ті самі", async ({ page }) => {
    const sent = await spyWrites(page);
    const card = cardOf({
      releases: [full({ id: "n", name: "Рік S02", hash: "n2", quality: "2160p" }), full({ id: "o", name: "Рік S01", hash: "o1", quality: "1080p", replaced: true })],
      plays: [NEW, OLD],
    });
    const asked: string[] = [];
    await openTitle(page, card, () => card, (release) => {
      asked.push(release);
      return { json: { state: "ready", url: `http://192.168.1.20:8096/web/#/details?id=${release}`, transcode: "no", reasons: [] } };
    });
    await expect(page.getByRole("link", { name: "Відтворити", exact: true })).toHaveAttribute("href", /id=n$/);
    await page.getByRole("tab", { name: "Історія" }).click();
    await versions(page).getByRole("button", { name: "Рік S01 · 1080p", exact: true }).click();
    await expect(page.getByRole("link", { name: "Відтворити", exact: true })).toHaveAttribute("href", /id=n$/);
    await page.getByRole("tab", { name: "Файл" }).click();
    await expect(page.locator('dt:text-is("Якість") + dd')).toHaveText("2160p");
    expect(await sent()).toEqual([]);
    expect(asked).toEqual(["n"]);
  });
});
