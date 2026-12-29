import type { Page } from "@playwright/test";

import type { Notice } from "../../src/notices/api";
import { bell, mockNotices, notice, noticesWindow } from "./support/notices";
import { rendered, stopClock } from "./support/page";
import { openBoard } from "./support/search";
import { BELL, expect, mockGet, test } from "./support/test";
import { nextPoll } from "./support/title";
import { mockWall } from "./support/wall";

// Дзвіночок: лічильник, вікно сповіщень, перехід за натисканням і «Пошук готовий», поки відкрите вікно пошуку.

const READ = { method: "POST", path: "/board/notifications/read" };
const NOT_FOUND = { status: 404, json: { code: "not_found" } };

// Вікно дзвіночка, відкрите натисканням на дзвіночок із такою назвою.
async function openBell(page: Page, name?: string) {
  await bell(page, name).click();
  const dialog = noticesWindow(page);
  await expect(dialog).toBeVisible();
  return dialog;
}

test.describe("дзвіночок: лічильник", () => {
  const counts: [number, string][] = [
    [2, "2"],
    [99, "99"],
    [100, "99+"],
  ];
  for (const [count, badge] of counts) {
    test(`нових ${String(count)} → на дзвіночку «${badge}», і кількість є в його назві`, async ({ page }) => {
      await mockNotices(page, Array.from({ length: count }, (_, n) => notice({ id: `n${String(n + 1)}` })));
      await openBoard(page);
      const button = bell(page, `Сповіщення, нових: ${String(count)}`);
      await expect(button).toBeVisible();
      await expect(button).toHaveText(badge);
      await expect(button.getByText(badge, { exact: true })).toBeVisible();
    });
  }

  test("нове з'являється саме, без перезавантаження", async ({ page }) => {
    const server = await mockNotices(page, [notice()]);
    await stopClock(page);
    await openBoard(page);
    await expect(bell(page, "Сповіщення, нових: 1")).toBeVisible();
    server.items = [notice({ id: "n2", kind: "remux", title: "✅ ремукс готовий", link: null }), ...server.items];
    await nextPoll(page);
    await expect(bell(page, "Сповіщення, нових: 2")).toBeVisible();
  });

  test("усе прочитано — без лічильника", async ({ page }) => {
    const server = await mockNotices(page, [notice({ unread: false })]);
    await openBoard(page);
    await expect.poll(() => server.reads).toBeGreaterThanOrEqual(1);
    await rendered(page);
    await expect(bell(page)).toBeVisible();
    await expect(bell(page)).not.toContainText(/\d/);
  });

  test("сервер не відповів — борда працює, лічильника нема", async ({ page }) => {
    let asked = 0;
    await mockGet(page, BELL, () => {
      asked += 1;
      return { status: 500 };
    });
    await stopClock(page);
    await openBoard(page);
    await nextPoll(page);
    await expect.poll(() => asked).toBe(2);
    await rendered(page);
    await expect(bell(page)).toBeVisible();
    await expect(bell(page)).not.toContainText(/\d/);
  });
});

test.describe("дзвіночок: вікно", () => {
  test("без сповіщень — «Сповіщень поки нема»", async ({ page }) => {
    await mockNotices(page, []);
    await openBoard(page);
    const dialog = await openBell(page);
    await expect(dialog.getByText("Сповіщень поки нема")).toBeVisible();
  });

  test("кожне сповіщення має вид, заголовок і текст", async ({ page }) => {
    await mockNotices(page, [
      notice(),
      notice({ id: "n2", kind: "search_ready", title: "🔎 дюна", text: "Знайшлося 12 роздач", link: { kind: "search", id: "s1" } }),
    ]);
    await openBoard(page);
    const dialog = await openBell(page, "Сповіщення, нових: 2");
    await expect(dialog.getByRole("button", { name: /Скачано.*готово в Jellyfin.*Dune/ })).toBeVisible();
    await expect(dialog.getByRole("button", { name: /Пошук готовий.*дюна.*Знайшлося 12 роздач/ })).toBeVisible();
  });

  test("відкрив — усе прочитано: лічильник зник, але нові у вікні ще позначені", async ({ page }) => {
    const server = await mockNotices(page, [notice(), notice({ id: "n2", unread: false, title: "Старе" })]);
    await stopClock(page);
    await openBoard(page);
    const dialog = await openBell(page, "Сповіщення, нових: 1");
    await expect.poll(() => server.writes).toEqual([READ]);
    await expect(bell(page)).not.toContainText(/\d/);
    await expect(dialog.getByRole("img", { name: "Нове", exact: true })).toHaveCount(1);
    await nextPoll(page);
    await expect.poll(() => server.reads).toBeGreaterThanOrEqual(2);
    await rendered(page);
    expect(server.writes).toEqual([READ]);
  });

  test("після перезавантаження прочитане лишається прочитаним", async ({ page }) => {
    const server = await mockNotices(page, [notice()]);
    await openBoard(page);
    await openBell(page, "Сповіщення, нових: 1");
    await expect.poll(() => server.writes).toEqual([READ]);
    await page.reload();
    await expect(page.getByRole("status")).toHaveText("Тут поки нічого немає");
    const dialog = await openBell(page);
    await expect(dialog.getByRole("button", { name: /^Скачано/ })).toBeVisible();
    await expect(dialog.getByRole("img", { name: "Нове", exact: true })).toHaveCount(0);
    await expect(bell(page)).not.toContainText(/\d/);
    expect(server.writes).toEqual([READ]);
  });

  test("друге відкриття — вже без позначки «Нове»", async ({ page }) => {
    await mockNotices(page, [notice()]);
    await stopClock(page);
    await openBoard(page);
    const first = await openBell(page, "Сповіщення, нових: 1");
    await expect(first.getByRole("img", { name: "Нове", exact: true })).toHaveCount(1);
    await expect(bell(page)).not.toContainText(/\d/);
    await first.getByRole("button", { name: "Закрити" }).click();
    await expect(first).toHaveCount(0);
    await nextPoll(page);
    const second = await openBell(page);
    await expect(second.getByRole("button", { name: /^Скачано/ })).toBeVisible();
    await expect(second.getByRole("img", { name: "Нове", exact: true })).toHaveCount(0);
  });
});

test.describe("дзвіночок: куди веде сповіщення", () => {
  // Що натискають, куди це веде й що там просить борда.
  const cases: { where: string; item: Notice; name: RegExp; path: string; api: string; reply: { status?: number; json: unknown } }[] = [
    { where: "тайтл", item: notice(), name: /^Скачано/, path: "/title/t1", api: "/board/titles/t1", reply: NOT_FOUND },
    {
      where: "пошук",
      item: notice({ kind: "add_failed", title: "Роздача 1", link: { kind: "search", id: "s1" } }),
      name: /^Не вдалося додати/,
      path: "/search/s1",
      api: "/board/searches/s1",
      reply: NOT_FOUND,
    },
    {
      where: "лист очікування",
      item: notice({ kind: "found", title: "🎬 Dune: зʼявилась роздача", link: { kind: "wait", id: "" } }),
      name: /^Знайшлося/,
      path: "/wait",
      api: "/board/waitlist",
      reply: { json: { items: [] } },
    },
  ];
  for (const { where, item, name, path, api, reply } of cases) {
    test(`веде на ${where} і закриває вікно`, async ({ page }) => {
      await mockNotices(page, [item]);
      await mockGet(page, api, reply);
      await openBoard(page);
      const dialog = await openBell(page, "Сповіщення, нових: 1");
      await dialog.getByRole("button", { name }).click();
      await expect(page).toHaveURL(path);
      await expect(noticesWindow(page)).toHaveCount(0);
    });
  }

  test("сповіщення без місця (ремукс) вікно не закриває й нікуди не веде", async ({ page }) => {
    await mockNotices(page, [notice({ kind: "remux", title: "✅ ремукс готовий", link: null })]);
    await openBoard(page);
    const dialog = await openBell(page, "Сповіщення, нових: 1");
    await expect(dialog.getByRole("button", { name: /^Ремукс/ })).toHaveCount(0);
    await expect(dialog.getByText("✅ ремукс готовий")).toBeVisible();
    await dialog.getByText("✅ ремукс готовий").click();
    await expect(dialog).toBeVisible();
    await expect(page).toHaveURL("/");
  });
});

test.describe("дзвіночок: дії сповіщень листа", () => {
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

  test("дії сповіщення — кнопки під ним, а без дій кнопок нема", async ({ page }) => {
    await mockNotices(page, [found(), notice({ id: "n2", kind: "remux", title: "✅ ремукс готовий", link: null })]);
    await openBoard(page);
    const dialog = await openBell(page, "Сповіщення, нових: 2");
    await expect(dialog.getByRole("button", { name: "Додати", exact: true })).toBeVisible();
    await expect(dialog.getByRole("button", { name: "Ще чекаємо", exact: true })).toBeVisible();
    await expect(dialog.getByRole("button")).toHaveCount(6); // дві дії, сповіщення, «Прибрати» двічі й «Закрити сповіщення»
  });

  test("натискання шле дію, показує відповідь, а закрите питання лишається без кнопок", async ({ page }) => {
    const server = await mockNotices(page, [found({ unread: false })]);
    await openBoard(page);
    const dialog = await openBell(page);
    await dialog.getByRole("button", { name: "Ще чекаємо", exact: true }).click();
    await expect(dialog.getByRole("status")).toHaveText("Ще чекаємо (на борді)");
    await expect(dialog.getByRole("button", { name: "Ще чекаємо", exact: true })).toHaveCount(0);
    expect(server.writes).toContainEqual(action("n1", "keep"));
  });

  test("відповідь «Пропозиція застаріла» видно людині, нічого не додано", async ({ page }) => {
    const server = await mockNotices(page, [found({ unread: false })]);
    server.answer = { status: "stale", text: "Пропозиція застаріла. Список: /wait" };
    await openBoard(page);
    const dialog = await openBell(page);
    await dialog.getByRole("button", { name: "Додати", exact: true }).click();
    await expect(dialog.getByRole("status")).toHaveText("Пропозиція застаріла. Список: /wait");
  });

  test("«Змінити умови» веде в лист очікування й закриває вікно", async ({ page }) => {
    const server = await mockNotices(page, [found({ kind: "add_failed", actions: [{ action: "conditions", label: "Змінити умови" }] })]);
    server.answer = { status: "info", text: "Умови змінюються на борді" };
    await mockGet(page, "/board/waitlist", { json: { items: [] } });
    await openBoard(page);
    const dialog = await openBell(page, "Сповіщення, нових: 1");
    await dialog.getByRole("button", { name: "Змінити умови", exact: true }).click();
    await expect(page).toHaveURL("/wait");
    await expect(noticesWindow(page)).toHaveCount(0);
  });
});

test.describe("дзвіночок: «Пошук готовий» і вікно пошуку", () => {
  const ready = (id: string) => notice({ id: `r-${id}`, kind: "search_ready", title: `🔎 ${id}`, link: { kind: "search", id } });
  const searchWindow = (page: Page) => page.getByRole("dialog", { name: "Пошук у мережі" });

  // Порожній дзвіночок і відкрите вікно пошуку `id`: перший список уже віддано, далі все вирішує опитування.
  async function openSearchWindow(page: Page, id: string) {
    const server = await mockNotices(page, []);
    await mockWall(page, []);
    await mockGet(page, `/board/searches/${id}`, NOT_FOUND);
    await stopClock(page);
    await page.goto(`/search/${id}`);
    await expect(searchWindow(page)).toBeVisible();
    await expect.poll(() => server.reads).toBeGreaterThanOrEqual(1);
    return server;
  }

  test("вікно цього пошуку відкрите — сповіщення прибирається й лічильник не росте", async ({ page }) => {
    const server = await openSearchWindow(page, "s1");
    server.items = [ready("s1")];
    await nextPoll(page);
    await expect.poll(() => server.writes).toEqual([{ method: "DELETE", path: "/board/notifications/r-s1" }]);
    await expect(bell(page)).toBeVisible();
    await expect(bell(page)).not.toContainText(/\d/);
  });

  test("вікно закрили — «Пошук готовий» чекає в дзвіночку", async ({ page }) => {
    const server = await openSearchWindow(page, "s1");
    await searchWindow(page).getByRole("button", { name: "Закрити" }).click();
    await expect(page).toHaveURL("/");
    await expect(page.getByRole("status")).toHaveText("Тут поки нічого немає");
    server.items = [ready("s1")];
    await nextPoll(page);
    await expect(bell(page, "Сповіщення, нових: 1")).toBeVisible();
    expect(server.writes).toEqual([]);
  });

  test("відкрите вікно іншого пошуку не глушить сповіщення про цей", async ({ page }) => {
    const server = await openSearchWindow(page, "s2");
    server.items = [ready("s1")];
    await nextPoll(page);
    await expect(bell(page, "Сповіщення, нових: 1")).toBeVisible();
    expect(server.writes).toEqual([]);
  });

  test("інші сповіщення про відкритий пошук (помилка додавання) лишаються", async ({ page }) => {
    const server = await openSearchWindow(page, "s1");
    server.items = [notice({ kind: "add_failed", title: "Роздача 1", link: { kind: "search", id: "s1" } })];
    await nextPoll(page);
    await expect(bell(page, "Сповіщення, нових: 1")).toBeVisible();
    expect(server.writes).toEqual([]);
  });
});
