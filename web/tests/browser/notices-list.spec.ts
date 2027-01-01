import type { Page } from "@playwright/test";

import type { Notice, NoticeKind } from "../../src/notices/api";
import { mockNotices, notice, noticesWindow } from "./support/notices";
import { stopClock } from "./support/page";
import { openBoard } from "./support/search";
import { BELL, expect, mockGet, mockSend, test } from "./support/test";
import { nextPoll } from "./support/title";
import { item, mockWall, wallLinks } from "./support/wall";

// Центр сповіщень, перелік і переходи: рядки, групи за часом, лічильник і крапки, станів «порожньо» й «сервер мовчить», розміри.

const NOT_FOUND = { status: 404, json: { code: "not_found" } };
const bell = (page: Page, name = "Сповіщення") => page.getByRole("navigation", { name: "Меню" }).getByRole("button", { name, exact: true });

async function openCenter(page: Page, name?: string) {
  await bell(page, name).click();
  const panel = noticesWindow(page);
  await expect(panel).toBeVisible();
  return panel;
}

// Усі види: сім чинних і дві події листа очікування. Кожен має назву, текст, час і постер чи значок.
const KINDS: { kind: NoticeKind; title: string; text: string; link: Notice["link"]; art: "poster" | "icon" }[] = [
  { kind: "downloaded", title: "⬇️ готово в Jellyfin", text: "Dune", link: { kind: "title", id: "t1" }, art: "poster" },
  { kind: "episodes", title: "📺 Severance · S01", text: "Нові серії: 4–5", link: { kind: "title", id: "t2" }, art: "poster" },
  { kind: "download_failed", title: "⚠️ скачування зупинилось", text: "Файли зникли", link: { kind: "title", id: "t3" }, art: "poster" },
  { kind: "decided", title: "Dune.torrent", text: "Додано стрім 1080p", link: { kind: "search", id: "s1" }, art: "icon" },
  { kind: "add_failed", title: "Роздача 1", text: "Не вдалося додати", link: { kind: "search", id: "s2" }, art: "icon" },
  { kind: "search_ready", title: "🔎 дюна", text: "Знайшлося 12 роздач", link: { kind: "search", id: "s3" }, art: "icon" },
  { kind: "remux", title: "✅ ремукс готовий", text: "Файл у Jellyfin", link: null, art: "icon" },
  { kind: "found", title: "🎬 Dune: зʼявилась роздача", text: "Знайдено в листі", link: { kind: "title", id: "w-abc" }, art: "poster" },
  { kind: "added", title: "➕ Dune додано з листа", text: "Стрім 1080p", link: { kind: "wait", id: "" }, art: "icon" },
];

test.describe("центр сповіщень: рядок", () => {
  for (const one of KINDS) {
    test(`${one.kind}: назва, текст, час і ${one.art === "poster" ? "постер" : "значок"}`, async ({ page }) => {
      await mockNotices(page, [notice({ kind: one.kind, title: one.title, text: one.text, link: one.link })]);
      await openBoard(page);
      const panel = await openCenter(page, "Сповіщення, нових: 1");
      const row = panel.getByRole("listitem");
      await expect(row).toHaveCount(1);
      await expect(row).toContainText(one.title);
      await expect(row).toContainText(one.text);
      await expect(row.locator("time")).toHaveAttribute("datetime", "2026-01-02T10:00:00Z");
      await expect(row.locator("time")).not.toHaveText("");
      await expect(row.locator(`[data-art="${one.art}"]`)).toBeVisible();
    });
  }

  test("постер тайтла бере малу копію, а запису листа — свою", async ({ page }) => {
    await mockNotices(page, [
      notice({ id: "n1", link: { kind: "title", id: "t1" } }),
      notice({ id: "n2", title: "Знайдено", link: { kind: "title", id: "w-abc" } }),
    ]);
    await openBoard(page);
    const panel = await openCenter(page, "Сповіщення, нових: 2");
    await expect(panel.locator('[data-art="poster"] img').first()).toHaveAttribute("src", "/works/t1/poster?size=small");
    await expect(panel.locator('[data-art="poster"] img').last()).toHaveAttribute("src", "/board/waitlist/abc/poster");
  });

  test("постера нема (сервер не віддав) → замість нього значок", async ({ page }) => {
    await mockNotices(page, [notice()]);
    await openBoard(page);
    await page.route((url) => url.pathname === "/works/t1/poster", (route) => route.fulfill(NOT_FOUND)); // після openBoard: той підміняє всі постери
    const panel = await openCenter(page, "Сповіщення, нових: 1");
    await expect(panel.locator('[data-art="icon"]')).toBeVisible();
    await expect(panel.locator('[data-art="poster"]')).toHaveCount(0);
  });
});

test.describe("центр сповіщень: групи за часом", () => {
  test("рядки лежать у групах: остання година, доба, тиждень, раніше — від найновіших", async ({ page }) => {
    // Час стоїть на 2026-01-01T01:00:00Z.
    await mockNotices(page, [
      notice({ id: "a", title: "Година", at: "2026-01-01T00:30:00Z" }),
      notice({ id: "b", title: "Доба", at: "2025-12-31T12:00:00Z" }),
      notice({ id: "c", title: "Тиждень", at: "2025-12-28T12:00:00Z" }),
      notice({ id: "d", title: "Давно", at: "2025-12-05T12:00:00Z" }),
    ]);
    await stopClock(page);
    await openBoard(page);
    const panel = await openCenter(page, "Сповіщення, нових: 4");
    await expect(panel.getByRole("heading", { level: 3 })).toHaveText(["За останню годину", "За останню добу", "За тиждень", "Раніше"]);
    const expected: [string, string][] = [["За останню годину", "Година"], ["За останню добу", "Доба"], ["За тиждень", "Тиждень"], ["Раніше", "Давно"]];
    for (const [group, title] of expected) {
      const section = panel.getByRole("group", { name: group });
      await expect(section.getByRole("listitem")).toHaveCount(1);
      await expect(section).toContainText(title);
    }
  });

  test("групи без сповіщень не показуються", async ({ page }) => {
    await mockNotices(page, [notice({ at: "2025-12-05T12:00:00Z" })]);
    await stopClock(page);
    await openBoard(page);
    const panel = await openCenter(page, "Сповіщення, нових: 1");
    await expect(panel.getByRole("heading", { level: 3 })).toHaveText(["Раніше"]);
  });
});

test.describe("центр сповіщень: лічильник і крапки на постерах", () => {
  test("відкрито центр → лічильник у меню обнулено, а крапки на постерах лишаються", async ({ page }) => {
    const server = await mockNotices(page, [notice(), notice({ id: "n2", title: "Друге" })]);
    await mockWall(page, [item(1, { title: "Дюна", available: true, unopened: true }), item(2, { available: true, new_episodes: true })]);
    await mockGet(page, "/board/waitlist", { json: { items: [] } });
    await page.goto("/");
    await expect(wallLinks(page)).toHaveCount(2);
    await expect(wallLinks(page).nth(0).getByText("Нове", { exact: true })).toBeVisible();
    const panel = await openCenter(page, "Сповіщення, нових: 2");
    await expect.poll(() => server.writes).toEqual([{ method: "POST", path: "/board/notifications/read" }]);
    await expect(bell(page)).not.toContainText(/\d/);
    await panel.getByRole("button", { name: "Закрити сповіщення" }).click();
    await expect(panel).toHaveCount(0);
    await expect(wallLinks(page).nth(0).getByText("Нове", { exact: true })).toBeVisible();
    await expect(wallLinks(page).nth(1).getByText("Нові серії", { exact: true })).toBeVisible();
  });
});

test.describe("центр сповіщень: куди веде", () => {
  test("тайтла вже нема → картка каже, що тут нічого нема, і її можна закрити", async ({ page }) => {
    await mockNotices(page, [notice()]);
    await mockGet(page, "/board/titles/t1", NOT_FOUND);
    await openBoard(page);
    const panel = await openCenter(page, "Сповіщення, нових: 1");
    await panel.getByRole("button", { name: /^Скачано/ }).click();
    await expect(page).toHaveURL("/title/t1");
    await expect(noticesWindow(page)).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Картка тайтла" }).getByRole("status")).toHaveText("Тайтла вже нема. Його могли прибрати.");
    await page.getByRole("button", { name: "Закрити", exact: true }).click();
    await expect(page).toHaveURL("/");
  });
});

test.describe("центр сповіщень: стани", () => {
  test("порожньо → «Сповіщень поки нема» з підказкою, без помилки", async ({ page }) => {
    await mockNotices(page, []);
    await openBoard(page);
    const panel = await openCenter(page);
    await expect(panel.getByRole("status")).toHaveText("Сповіщень поки нема");
    await expect(panel).toContainText("Тут з’являться оновлення роздач і результати пошуку.");
    await expect(panel.getByRole("alert")).toHaveCount(0);
  });

  test("сервер не відповідає → окремий стан із «Повторити», а потім список", async ({ page }) => {
    let answering = false;
    await mockGet(page, BELL, () => (answering ? { json: { unread: 1, items: [notice()] } } : { status: 500 }));
    await mockSend(page, "POST", `${BELL}/read`, { status: 204 });
    await openBoard(page);
    const panel = await openCenter(page);
    await expect(panel.getByRole("alert")).toContainText("Не вдалося завантажити сповіщення");
    await expect(panel.getByText("Сповіщень поки нема")).toHaveCount(0);
    answering = true;
    await panel.getByRole("button", { name: "Повторити" }).click();
    await expect(panel.getByRole("button", { name: /^Скачано/ })).toBeVisible();
    await expect(panel.getByRole("alert")).toHaveCount(0);
  });

  test("сервер замовк після списку → список лишається, зверху попередження", async ({ page }) => {
    let answering = true;
    await mockGet(page, BELL, () => (answering ? { json: { unread: 0, items: [notice({ unread: false })] } } : { status: 500 }));
    await stopClock(page);
    await openBoard(page);
    const panel = await openCenter(page);
    await expect(panel.getByRole("button", { name: /^Скачано/ })).toBeVisible();
    answering = false;
    await nextPoll(page);
    await expect(panel.getByRole("alert")).toContainText("Сервер не відповідає");
    await expect(panel.getByRole("button", { name: /^Скачано/ })).toBeVisible();
  });
});

test.describe("центр сповіщень: розміри", () => {
  const SIZES = [
    { width: 834, height: 1194, panel: 420 },
    { width: 1194, height: 834, panel: 420 },
    { width: 1440, height: 900, panel: 480 },
    { width: 2560, height: 1440, panel: 480 },
  ];
  for (const { width, height, panel: wide } of SIZES) {
    test(`${String(width)}×${String(height)}: панель праворуч на всю висоту, ${String(wide)} px, без прокручування вбік`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      const long = "Дуже-довга-назва-без-пробілів-".repeat(8);
      await mockNotices(page, Array.from({ length: 12 }, (_, n) => notice({ id: `n${String(n)}`, title: long, text: long })));
      await openBoard(page);
      const panel = await openCenter(page, "Сповіщення, нових: 12");
      const box = await panel.boundingBox();
      if (box === null) throw new Error("панелі нема");
      expect(box.width).toBeGreaterThanOrEqual(wide - 1);
      expect(box.width).toBeLessThanOrEqual(wide + 1);
      expect(box.x + box.width).toBeLessThanOrEqual(width);
      expect(box.x + box.width).toBeGreaterThan(width - 40);
      expect(box.height).toBeGreaterThan(height - 140); // вгорі відступ під меню, внизу поле
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
      expect(await panel.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
    });
  }
});
