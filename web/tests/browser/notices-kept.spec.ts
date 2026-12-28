import type { Page } from "@playwright/test";

import type { Notice } from "../../src/notices/api";
import { mockNotices, notice, noticesWindow } from "./support/notices";
import { stopClock } from "./support/page";
import { openBoard } from "./support/search";
import { expect, mockGet, test } from "./support/test";
import { nextPoll } from "./support/title";

// Центр сповіщень: що вже трималось у вікні дзвіночка до бічної панелі (тести пройшли б і до коду): дії листа, закриття Esc,
// відповіді «застаріла» й «уже вирішено», нове без перезавантаження. Тепер ті самі вимоги перевіряються на панелі.

const NOT_FOUND = { status: 404, json: { code: "not_found" } };
const bell = (page: Page, name = "Сповіщення") => page.getByRole("navigation", { name: "Меню" }).getByRole("button", { name, exact: true });

async function openCenter(page: Page, name?: string) {
  await bell(page, name).click();
  const panel = noticesWindow(page);
  await expect(panel).toBeVisible();
  return panel;
}

const found = (patch: Partial<Notice> = {}) =>
  notice({
    kind: "found",
    title: "🎬 Dune: зʼявилась роздача",
    link: { kind: "wait", id: "" },
    actions: [
      { action: "add", label: "Додати" },
      { action: "keep", label: "Ще чекаємо" },
    ],
    ...patch,
  });
const action = (id: string, name: string) => ({ method: "POST", path: `/board/notifications/${id}/actions/${name}` });

test.describe("центр сповіщень: що вже трималось", () => {
  test("виконана дія показує результат, кнопок більше нема, надіслано одну дію", async ({ page }) => {
    const server = await mockNotices(page, [found({ unread: false })]);
    server.answer = { status: "done", text: "Додано (на борді)" };
    await openBoard(page);
    const panel = await openCenter(page);
    await panel.getByRole("button", { name: "Додати", exact: true }).click();
    await expect(panel.getByRole("status")).toHaveText("Додано (на борді)");
    await expect(panel.getByRole("button", { name: "Додати", exact: true })).toHaveCount(0);
    await expect(panel.getByRole("button", { name: "Ще чекаємо", exact: true })).toHaveCount(0);
    expect(server.writes.filter((write) => write.path.includes("/actions/"))).toEqual([action("n1", "add")]);
  });
  test("застаріла дія: це видно, кнопок нема й нічого не виконано", async ({ page }) => {
    const server = await mockNotices(page, [found({ unread: false })]);
    server.answer = { status: "stale", text: "Пропозиція застаріла. Список: /wait" };
    await openBoard(page);
    const panel = await openCenter(page);
    await panel.getByRole("button", { name: "Додати", exact: true }).click();
    await expect(panel.getByRole("status")).toHaveText("Пропозиція застаріла. Список: /wait");
    await expect(panel.getByRole("button", { name: "Додати", exact: true })).toHaveCount(0);
    expect(server.writes).toEqual([action("n1", "add")]);
  });
  test("закрили в Telegram, поки панель відкрита: кнопки зникають, а відповідь на старе натискання — «уже вирішено»", async ({ page }) => {
    const server = await mockNotices(page, [found({ unread: false })]);
    server.answer = { status: "resolved", text: "Уже вирішено в Telegram: Додано" };
    await openBoard(page);
    const panel = await openCenter(page);
    await panel.getByRole("button", { name: "Ще чекаємо", exact: true }).click();
    await expect(panel.getByRole("status")).toHaveText("Уже вирішено в Telegram: Додано");
    await expect(panel.getByRole("button", { name: "Ще чекаємо", exact: true })).toHaveCount(0);
  });
  test("збій дії: людина бачить, що не вийшло, кнопки лишаються для повтору", async ({ page }) => {
    await mockNotices(page, [found({ unread: false })]);
    await page.route((url) => url.pathname.includes("/actions/"), (route) => route.fulfill({ status: 500, json: {} }));
    await openBoard(page);
    const panel = await openCenter(page);
    await panel.getByRole("button", { name: "Додати", exact: true }).click();
    await expect(panel.getByRole("status")).toHaveText("Не вдалося виконати дію, спробуй ще раз");
    await expect(panel.getByRole("button", { name: "Додати", exact: true })).toBeEnabled();
  });
  test("Esc закриває панель, фокус повертається на «Сповіщення» в меню", async ({ page }) => {
    await mockNotices(page, [notice()]);
    await openBoard(page);
    await openCenter(page, "Сповіщення, нових: 1");
    await page.keyboard.press("Escape");
    await expect(noticesWindow(page)).toHaveCount(0);
    await expect(bell(page)).toBeFocused();
  });
  test("клік у самій панелі її не закриває", async ({ page }) => {
    await mockNotices(page, [notice({ link: null })]);
    await openBoard(page);
    const panel = await openCenter(page, "Сповіщення, нових: 1");
    await panel.getByRole("heading", { name: "Сповіщення" }).click();
    await panel.getByText("⬇️ готово в Jellyfin").click();
    await expect(panel).toBeVisible();
  });
  test("Enter на рядку відкриває місце, куди веде сповіщення", async ({ page }) => {
    await mockNotices(page, [found({ unread: false, actions: [] })]);
    await mockGet(page, "/board/waitlist", { json: { items: [] } });
    await openBoard(page);
    const panel = await openCenter(page);
    await panel.getByRole("button", { name: /^Знайшлося/ }).focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/wait");
  });

  test("пошуку вже нема → вікно пошуку каже, що він застарів", async ({ page }) => {
    await mockNotices(page, [notice({ kind: "search_ready", title: "🔎 дюна", link: { kind: "search", id: "s1" } })]);
    await mockGet(page, "/board/searches/s1", NOT_FOUND);
    await openBoard(page);
    const panel = await openCenter(page, "Сповіщення, нових: 1");
    await panel.getByRole("button", { name: /^Пошук готовий/ }).click();
    await expect(page).toHaveURL("/search/s1");
    await expect(page.getByRole("dialog", { name: "Пошук у мережі" })).toContainText("Пошук застарів або не знайдений");
  });
  test("нове сповіщення з'являється в уже відкритому центрі без перезавантаження", async ({ page }) => {
    const server = await mockNotices(page, [notice({ unread: false })]);
    await stopClock(page);
    await openBoard(page);
    const panel = await openCenter(page);
    await expect(panel.getByRole("listitem")).toHaveCount(1);
    server.items = [notice({ id: "n2", kind: "remux", title: "✅ ремукс готовий", link: null, at: "2026-01-01T01:00:00Z" }), ...server.items];
    await nextPoll(page);
    await expect(panel.getByRole("listitem")).toHaveCount(2);
    await expect(panel.getByRole("listitem").first()).toContainText("✅ ремукс готовий");
  });
});
