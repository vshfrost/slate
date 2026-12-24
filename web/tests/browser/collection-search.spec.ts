import type { Page } from "@playwright/test";

import type { WallItem } from "../../src/api";
import { bodies, expect, mockGet, mockSend, test } from "./support/test";
import { entry, WAITLIST } from "./support/waitlist";
import { item, mockPosters, mockWall, wallLinks, wallPart } from "./support/wall";

// Слова з картки SL-117: пошук у колекції й листі очікування, п'ять фільтрів.
const DUNE = item(1, { id: "dune", title: "Дюна", year: 2021, available: true });
const PROPHECY = item(2, { id: "prophecy", title: "Дюна: Пророцтво", year: 2024, watched: true });
const MATRIX = item(3, { id: "matrix", title: "Матриця", year: 1999, downloading: 40 });
const ALL = [DUNE, PROPHECY, MATRIX];
const SERIES = new Set(["prophecy"]);

const FILTER_NAMES = ["На телевізорі", "Усе додане", "Серіали", "Переглянуте", "Скачуються"];
const RESET = "Скинути пошук та фільтри";

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const panel = (page: Page) => page.getByRole("dialog", { name: "Пошук", exact: true });
const field = (page: Page) => panel(page).getByRole("textbox", { name: "Що шукати" });
const filters = (page: Page) => panel(page).getByRole("group", { name: "Фільтри" });
const filter = (page: Page, name: string) => filters(page).getByRole("button", { name });
const reset = (page: Page) => page.getByRole("button", { name: RESET });
const waitGroup = (page: Page) => page.getByRole("region", { name: /^Лист очікування/ });

const NARROW: Record<string, (wall: WallItem) => boolean> = {
  tv: (wall) => wall.available,
  all: () => true,
  series: (wall) => SERIES.has(wall.id),
  watched: (wall) => wall.watched,
  downloading: (wall) => wall.downloading !== null,
};

// Стіна, як її віддає сервер: `q` — слова в назві чи році, `filter` — один із п'яти; без них — усе.
function serve(url: URL) {
  const words = (url.searchParams.get("q") ?? "").toLowerCase().split(/\s+/).filter(Boolean);
  const keep = NARROW[url.searchParams.get("filter") ?? "all"] ?? NARROW.all;
  const found = ALL.filter((wall) => {
    const text = `${wall.title} ${String(wall.year)}`.toLowerCase();
    return keep?.(wall) === true && words.every((word) => text.includes(word));
  });
  return wallPart(url, found);
}

async function openWall(page: Page, waiting = [entry({ id: "w1", title: "Дюна: Частина третя", year: 2027 })]) {
  const walls = await mockWall(page, serve);
  await mockGet(page, WAITLIST, { json: { items: waiting } });
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(ALL.length);
  return { walls };
}

async function openPanel(page: Page): Promise<void> {
  await menu(page).getByRole("button", { name: "Пошук" }).click();
  await expect(field(page)).toBeFocused();
}

// Закрити вікно, щоб бачити стіну: запит і фільтр лишаються.
async function closePanel(page: Page): Promise<void> {
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await expect(panel(page)).toHaveCount(0);
}

const lastQuery = (walls: URL[]) => walls.at(-1)?.searchParams.get("q") ?? null;
const lastFilter = (walls: URL[]) => walls.at(-1)?.searchParams.get("filter") ?? null;

test.describe("пошук у колекції", () => {
  test("введення звужує стіну до збігів за українською назвою й роком", async ({ page }) => {
    const { walls } = await openWall(page);
    await openPanel(page);
    await field(page).fill("дюна");
    await expect.poll(() => lastQuery(walls)).toBe("дюна");
    await closePanel(page);
    await expect(wallLinks(page)).toHaveCount(2);
    await expect(wallLinks(page).first()).toHaveAccessibleName(/Дюна/);
    await openPanel(page);
    await field(page).fill("1999");
    await expect.poll(() => lastQuery(walls)).toBe("1999");
    await closePanel(page);
    await expect(wallLinks(page)).toHaveCount(1);
    await expect(wallLinks(page)).toHaveAccessibleName("Матриця, скачується, 40%");
  });

  test("введення шукає за оригінальною назвою: слово йде на сервер як є", async ({ page }) => {
    const { walls } = await openWall(page);
    await openPanel(page);
    await field(page).fill("The Matrix");
    await expect.poll(() => lastQuery(walls)).toBe("The Matrix");
  });

  test("пошук нічого не питає в трекерів: лише стіна й лист очікування", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    const { walls } = await openWall(page);
    await openPanel(page);
    await field(page).fill("дюна");
    await expect.poll(() => lastQuery(walls)).toBe("дюна");
    expect(sent).toHaveLength(0);
  });

  test("збіги з листа очікування — окремою групою під стіною", async ({ page }) => {
    await openWall(page);
    await openPanel(page);
    await field(page).fill("дюна");
    await closePanel(page);
    await expect(waitGroup(page)).toBeVisible();
    await expect(waitGroup(page).getByRole("heading", { name: "Лист очікування · 1" })).toBeVisible();
    await expect(waitGroup(page).getByRole("link", { name: /Дюна: Частина третя/ })).toHaveAttribute("href", "/wait");
    await expect(waitGroup(page).getByRole("img", { name: "Ще чекаємо" })).toBeVisible();
    await expect(wallLinks(page)).toHaveCount(2);
  });

  test("поле сховано — запит не скидається", async ({ page }) => {
    await openWall(page);
    await openPanel(page);
    await field(page).fill("дюна");
    await closePanel(page);
    await expect(wallLinks(page)).toHaveCount(2);
    await openPanel(page);
    await expect(field(page)).toHaveValue("дюна");
  });

  test("хрестик біля результатів скидає пошук і фільтр разом", async ({ page }) => {
    const { walls } = await openWall(page);
    await openPanel(page);
    await field(page).fill("дюна");
    await filter(page, "Переглянуте").click();
    await closePanel(page);
    await expect(wallLinks(page)).toHaveCount(1);
    await reset(page).click();
    await expect(wallLinks(page)).toHaveCount(3);
    await expect(reset(page)).toHaveCount(0);
    expect(lastQuery(walls)).toBeNull();
    expect(lastFilter(walls)).toBeNull();
    await openPanel(page);
    await expect(field(page)).toHaveValue("");
    await expect(filter(page, "Усе додане")).toHaveAttribute("aria-pressed", "true");
  });

  test("збігів нема — сказано, є «Знайти в мережі», що шукає той самий запит", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await mockGet(page, "/board/searches/abc", { json: { id: "abc", query: "Інтерстеллар", title: null, year: null, status: "searching", checked: 0, total: 0, message: null, notes: [], on_tv: null, groups: [], best_download: null } });
    await openWall(page, []);
    await openPanel(page);
    await field(page).fill("Інтерстеллар");
    await closePanel(page);
    await expect(page.getByRole("status")).toHaveText(/Збігів немає/);
    await page.getByRole("main").getByRole("button", { name: "Знайти в мережі" }).click();
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Інтерстеллар" }]);
  });

  test("збігів у колекції нема, а в листі очікування є — стіни не ховають, «Збігів немає» не кажуть", async ({ page }) => {
    await openWall(page);
    await openPanel(page);
    await field(page).fill("частина третя");
    await closePanel(page);
    await expect(waitGroup(page).getByRole("link", { name: /Дюна: Частина третя/ })).toBeVisible();
    await expect(page.getByText("Збігів немає")).toHaveCount(0);
  });

  test("Escape: спершу ховає фільтри, потім закриває вікно, запит лишається", async ({ page }) => {
    await openWall(page);
    await openPanel(page);
    await field(page).fill("дюна");
    await expect(filters(page)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(filters(page)).toHaveCount(0);
    await expect(panel(page)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(panel(page)).toHaveCount(0);
    await openPanel(page);
    await expect(field(page)).toHaveValue("дюна");
  });
});

test.describe("фільтри", () => {
  test("фокус у полі — п'ять фільтрів по порядку, типово «Усе додане»", async ({ page }) => {
    await openWall(page);
    await openPanel(page);
    await expect(filters(page).getByRole("button")).toHaveText(FILTER_NAMES);
    await expect(filter(page, "Усе додане")).toHaveAttribute("aria-pressed", "true");
    for (const name of FILTER_NAMES.filter((name) => name !== "Усе додане")) {
      await expect(filter(page, name)).toHaveAttribute("aria-pressed", "false");
    }
  });

  test("фокус поза полем — фільтрів не видно", async ({ page }) => {
    await openWall(page);
    await openPanel(page);
    await expect(filters(page)).toBeVisible();
    await panel(page).getByRole("button", { name: "Закрити" }).focus();
    await expect(filters(page)).toHaveCount(0);
  });

  test("кожен фільтр звужує стіну, «Усе додане» повертає все", async ({ page }) => {
    const { walls } = await openWall(page);
    await openPanel(page);
    const cases: [string, string | null, string[]][] = [
      ["На телевізорі", "tv", ["Дюна"]],
      ["Серіали", "series", ["Дюна: Пророцтво"]],
      ["Переглянуте", "watched", ["Дюна: Пророцтво"]],
      ["Скачуються", "downloading", ["Матриця"]],
      ["Усе додане", null, ["Дюна", "Дюна: Пророцтво", "Матриця"]],
    ];
    for (const [name, code, titles] of cases) {
      await filter(page, name).click();
      await expect(filter(page, name)).toHaveAttribute("aria-pressed", "true");
      await expect.poll(() => lastFilter(walls)).toBe(code);
      await closePanel(page);
      await expect(wallLinks(page)).toHaveCount(titles.length);
      for (const [n, title] of titles.entries()) await expect(wallLinks(page).nth(n)).toHaveAccessibleName(new RegExp(`^${title}`));
      await openPanel(page);
    }
  });

  test("фільтр і пошук діють разом: на сервер ідуть обидва", async ({ page }) => {
    const { walls } = await openWall(page);
    await openPanel(page);
    await field(page).fill("дюна");
    await filter(page, "Серіали").click();
    await expect.poll(() => [lastQuery(walls), lastFilter(walls)]).toEqual(["дюна", "series"]);
    await closePanel(page);
    await expect(wallLinks(page)).toHaveCount(1);
    await expect(page.getByRole("main").getByText("Серіали · «дюна» · 1")).toBeVisible();
  });

  test("поле сховано — фільтр не скидається", async ({ page }) => {
    await openWall(page);
    await openPanel(page);
    await filter(page, "Скачуються").click();
    await closePanel(page);
    await expect(wallLinks(page)).toHaveCount(1);
    await expect(page.getByRole("main").getByText("Скачуються · 1")).toBeVisible();
    await openPanel(page);
    await expect(filter(page, "Скачуються")).toHaveAttribute("aria-pressed", "true");
  });

  test("фільтр без збігів: «Немає таких тайтлів» і без «Знайти в мережі»", async ({ page }) => {
    await mockPosters(page);
    await mockWall(page, (url) => (url.searchParams.get("filter") === "series" ? wallPart(url, []) : wallPart(url, [DUNE])));
    await mockGet(page, WAITLIST, { json: { items: [] } });
    await page.goto("/");
    await expect(wallLinks(page)).toHaveCount(1);
    await openPanel(page);
    await filter(page, "Серіали").click();
    await closePanel(page);
    await expect(page.getByRole("status")).toHaveText("Немає таких тайтлів");
    await expect(page.getByRole("main").getByRole("button", { name: "Знайти в мережі" })).toHaveCount(0);
  });

  test("стрілки ходять по фільтрах, Enter вибирає, Escape вертає в поле", async ({ page }) => {
    const { walls } = await openWall(page);
    await openPanel(page);
    await page.keyboard.press("ArrowDown");
    await expect(filter(page, "Усе додане")).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(filter(page, "Серіали")).toBeFocused();
    await page.keyboard.press("ArrowUp");
    await page.keyboard.press("ArrowUp");
    await expect(filter(page, "На телевізорі")).toBeFocused();
    await page.keyboard.press("ArrowUp");
    await expect(filter(page, "Скачуються")).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(filter(page, "Скачуються")).toHaveAttribute("aria-pressed", "true");
    await expect.poll(() => lastFilter(walls)).toBe("downloading");
    await page.keyboard.press("Escape");
    await expect(field(page)).toBeFocused();
    await expect(panel(page)).toBeVisible();
  });
});
