import type { Locator, Page } from "@playwright/test";

import { mockCatalogPosters, row, searchView, GB } from "./support/search";
import { bodies, expect, mockGet, mockSend, test, type Reply } from "./support/test";
import { mockWall } from "./support/wall";

// Видача: постер, сезон, хід перевірки, рядки з порадою, швидкістю й місцем, заміна, питання проти поради, лист очікування, розміри.

const SEARCH = "/board/searches/abc";
const WAIT = `${SEARCH}/wait`;
const STABLE = "Найстабільніший стрім";

const stream = row(1, "4K Dolby Vision", "WEB-DL", { mark: "stream", badge: STABLE });
const download = row(4, "1080p", "BDRip", { action: "download", reason: "скачати ~5 год", have_mbps: 9, size: 12 * GB, best_download: true });
const READY = searchView({ groups: [{ heading: "Українською", rows: [stream] }], best_download: download });

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const results = (page: Page) => page.getByRole("dialog", { name: /Дюна|Слово пацана/ });
const line = (page: Page, name: string) => page.getByRole("listitem", { name, exact: true });

async function openSearch(page: Page, view = READY): Promise<void> {
  await mockCatalogPosters(page);
  await mockGet(page, SEARCH, { json: view });
  await page.goto("/search/abc");
  await expect(results(page)).toBeVisible();
}

const series = (patch: Parameters<typeof searchView>[0] = {}) =>
  searchView({ title: "Слово пацана", query: "Слово пацана", year: 2023, kind: "tv", tmdb_id: 33, season: 2, groups: READY.groups, ...patch });

test.describe("шапка видачі", () => {
  test("постер, назва, рік і тип тайтла", async ({ page }) => {
    await openSearch(page, { ...READY, poster: "https://image.tmdb.org/t/p/w500/dune.jpg" });
    await expect(results(page).locator("img").first()).toHaveAttribute("src", "https://image.tmdb.org/t/p/w500/dune.jpg");
    await expect(results(page).getByText("2024 · Фільм", { exact: true })).toBeVisible();
    await expect(results(page).getByRole("group", { name: "Сезон" })).toHaveCount(0);
  });

  test("без постера — «Без постера»", async ({ page }) => {
    await openSearch(page);
    await expect(results(page).getByRole("img", { name: "Без постера" })).toBeVisible();
  });
});

test.describe("сезон серіалу", () => {
  const seasonGroup = (page: Page) => results(page).getByRole("group", { name: "Сезон" });

  test("для серіалу видно сезон, за яким шукали", async ({ page }) => {
    await openSearch(page, series());
    await expect(results(page).getByText("2023 · Серіал", { exact: true })).toBeVisible();
    await expect(seasonGroup(page).getByText("Сезон 2", { exact: true })).toBeVisible();
  });

  test("«Наступний сезон» запускає той самий пошук з іншим сезоном і веде на нову видачу", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "def" } });
    await mockGet(page, "/board/searches/def", { json: series({ id: "def", season: 3 }) });
    await openSearch(page, series());
    await seasonGroup(page).getByRole("button", { name: "Наступний сезон" }).click();
    await expect(page).toHaveURL("/search/def");
    expect(bodies(sent)).toEqual([{ query: "Слово пацана", tmdb_id: 33, kind: "tv", season: 3 }]);
    await expect(seasonGroup(page).getByText("Сезон 3", { exact: true })).toBeVisible();
  });

  test("«Попередній сезон» знижує сезон, а в першому вимкнений", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "def" } });
    await mockGet(page, "/board/searches/def", { json: series({ id: "def", season: 1 }) });
    await openSearch(page, series());
    await seasonGroup(page).getByRole("button", { name: "Попередній сезон" }).click();
    await expect(page).toHaveURL("/search/def");
    expect(bodies(sent)).toEqual([{ query: "Слово пацана", tmdb_id: 33, kind: "tv", season: 1 }]);
    await expect(seasonGroup(page).getByRole("button", { name: "Попередній сезон" })).toBeDisabled();
  });

  test("серіал без вибраного сезону — «Усі сезони», змінити сезон не можна", async ({ page }) => {
    await openSearch(page, series({ season: null, status: "searching", groups: [] }));
    await expect(seasonGroup(page).getByText("Усі сезони", { exact: true })).toBeVisible();
    await expect(seasonGroup(page).getByRole("button")).toHaveCount(0);
  });

  test("пошук за текстом сезону не має", async ({ page }) => {
    await openSearch(page, series({ chosen: false, tmdb_id: null, kind: null, season: null }));
    await expect(results(page).getByRole("group", { name: "Сезон" })).toHaveCount(0);
  });
});

test.describe("хід перевірки", () => {
  test("видно «Перевірено 2 з 5», готову роздачу можна додати, у лист очікування — теж", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/1`, { status: 202, json: { status: "adding" } });
    await openSearch(page, { ...READY, status: "checking", checked: 2, total: 5 });
    await expect(results(page).getByText("Перевірено 2 з 5")).toBeVisible();
    await expect(results(page).getByRole("progressbar", { name: "Перевірено" })).toHaveAttribute("aria-valuenow", "40");
    await expect(results(page).getByRole("button", { name: "Додати до автопошуку" })).toBeVisible();
    await line(page, "4K Dolby Vision · WEB-DL").getByRole("button", { name: "Додати до колекції" }).click();
    await expect.poll(() => bodies(sent)).toEqual([{ action: "stream", confirmed: false }]);
  });
});

test.describe("місце", () => {
  test("роздача не вміщається — «Завантажити» вимкнено, видно, скільки бракує", async ({ page }) => {
    await openSearch(page, { ...READY, space_left: 10 * GB });
    const item = line(page, "1080p · BDRip");
    await expect(item.getByRole("button", { name: "Завантажити · 12 ГБ" })).toBeDisabled();
    await expect(item.getByText("Бракує 2 ГБ. Потрібно 12 ГБ, доступно 10 ГБ", { exact: true })).toBeVisible();
  });



});

test.describe("роздача вже є", () => {
  test("«У колекції» замість дії, з тим, що сказав сервер", async ({ page }) => {
    const added = row(1, "4K Dolby Vision", "WEB-DL", { mark: "stream", added: "✅ вже на стрімі" });
    await openSearch(page, searchView({ groups: [{ heading: "Українською", rows: [added] }] }));
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await expect(item.getByText("У колекції", { exact: true })).toBeVisible();
    await expect(item.getByText("вже на стрімі", { exact: true })).toBeVisible();
    await expect(item.getByText(/✅/)).toHaveCount(0);
    await expect(item.getByRole("button", { name: "Додати до колекції" })).toHaveCount(0);
  });

  test("сервер каже, що роздача вже додана, — рядок стає «У колекції»", async ({ page }) => {
    await mockSend(page, "POST", `${SEARCH}/rows/1`, { json: { status: "already", added: "✅ вже на стрімі" } });
    await openSearch(page);
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await item.getByRole("button", { name: "Додати до колекції" }).click();
    await expect(item.getByText("У колекції", { exact: true })).toBeVisible();
  });
});

test.describe("заміна активної версії", () => {
  const onTv = { ...READY, on_tv: { hint: "Уже на телевізорі" } };
  const ask = "Замінити поточну версію на телевізорі?";

  test("є активна версія — перед додаванням попередження, запиту ще нема", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/1`, { status: 202, json: { status: "adding" } });
    await openSearch(page, onTv);
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await item.getByRole("button", { name: "Додати до колекції" }).click();
    await expect(item.getByRole("alert")).toContainText(ask);
    expect(sent).toHaveLength(0);
  });

  test("«Замінити» додає роздачу", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/1`, { status: 202, json: { status: "adding" } });
    await openSearch(page, onTv);
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await item.getByRole("button", { name: "Додати до колекції" }).click();
    await item.getByRole("button", { name: "Замінити" }).click();
    await expect(item.getByText("Додається…")).toBeVisible();
    await expect.poll(() => bodies(sent)).toEqual([{ action: "stream", confirmed: false }]);
  });

  test("«Скасувати» нічого не шле й вертає кнопку", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/1`, { status: 202, json: { status: "adding" } });
    await openSearch(page, onTv);
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await item.getByRole("button", { name: "Додати до колекції" }).click();
    await item.getByRole("button", { name: "Скасувати" }).click();
    await expect(item.getByRole("button", { name: "Додати до колекції" })).toBeVisible();
    expect(sent).toHaveLength(0);
  });

});

test.describe("дія проти поради", () => {
  const question = "Порада — стрімити, а ти просиш інше. Додати все одно?";

  test("сервер питає — рядок питає, «Додати все одно» шле підтвердження", async ({ page }) => {
    let first = true;
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/4`, () => {
      const answer: Reply = first ? { status: 409, json: { code: "needs_confirmation", message: question } } : { status: 202, json: { status: "adding" } };
      first = false;
      return answer;
    });
    await openSearch(page);
    const item = line(page, "1080p · BDRip");
    await item.getByRole("button", { name: "Завантажити · 12 ГБ" }).click();
    await expect(item.getByRole("alert")).toContainText(question);
    await item.getByRole("button", { name: "Додати все одно" }).click();
    await expect(item.getByText("Додається…")).toBeVisible();
    await expect.poll(() => bodies(sent)).toEqual([
      { action: "download", confirmed: false },
      { action: "download", confirmed: true },
    ]);
  });

  test("«Скасувати» не шле підтвердження", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/4`, { status: 409, json: { code: "needs_confirmation", message: question } });
    await openSearch(page);
    const item = line(page, "1080p · BDRip");
    await item.getByRole("button", { name: "Завантажити · 12 ГБ" }).click();
    await item.getByRole("button", { name: "Скасувати" }).click();
    await expect(item.getByRole("button", { name: "Завантажити · 12 ГБ" })).toBeVisible();
    expect(sent).toHaveLength(1);
  });
});

test.describe("пошук за текстом і сумнівний збіг", () => {
  const doubtful = row(1, "1080p", "WEB-DL", { mark: "stream", title: "Dune.1984.1080p.WEB-DL" });

  test("пошук за текстом попереджає, що тайтл не вибрано", async ({ page }) => {
    await openSearch(page, searchView({ chosen: false, tmdb_id: null, kind: null, groups: [{ heading: "Українською", rows: [doubtful] }] }));
    await expect(results(page).getByText("Пошук за текстом: перевір, що це потрібний твір", { exact: true })).toBeVisible();
  });

  test("сумнівна роздача показує свою назву з попередженням, і воно лишається", async ({ page }) => {
    await openSearch(page, searchView({ chosen: false, tmdb_id: null, kind: null, groups: [{ heading: "Українською", rows: [doubtful] }] }));
    await expect(line(page, "1080p · WEB-DL").getByText("Сумнівний збіг: Dune.1984.1080p.WEB-DL", { exact: true })).toBeVisible();
  });

});

test.describe("лист очікування з видачі", () => {
  const work = { tmdb_id: 1, kind: "movie", title: "Дюна: Частина друга", year: 2024 };

  test("вибраний тайтл кладеться в лист одразу, без питання, і про це сказано", async ({ page }) => {
    await mockGet(page, WAIT, { json: { status: "chosen", work, season: null } });
    const sent = await mockSend(page, "POST", WAIT, { json: { status: "added" } });
    await openSearch(page);
    await results(page).getByRole("button", { name: "Додати до автопошуку" }).click();
    await expect(page.getByText("Додано в лист очікування")).toBeVisible();
    await expect(page.getByText("Це той фільм?")).toHaveCount(0);
    expect(bodies(sent)).toEqual([{ tmdb_id: 1, kind: "movie" }]);
  });

  test("серіал: кладеться вибраний сезон, а не питання", async ({ page }) => {
    await mockGet(page, WAIT, { json: { status: "chosen", work: { ...work, kind: "tv", tmdb_id: 33 }, season: 2 } });
    const sent = await mockSend(page, "POST", WAIT, { json: { status: "added" } });
    await openSearch(page, series());
    await results(page).getByRole("button", { name: "Додати до автопошуку" }).click();
    await expect(page.getByText("Додано в лист очікування")).toBeVisible();
    expect(bodies(sent)).toEqual([{ tmdb_id: 33, kind: "tv" }]);
  });

  test("пошук за текстом, як і раніше, питає, чи це той твір", async ({ page }) => {
    await mockGet(page, WAIT, { json: { status: "confirm", work, season: null } });
    await openSearch(page, searchView({ chosen: false, tmdb_id: null, kind: null, groups: READY.groups }));
    await results(page).getByRole("button", { name: "Додати до автопошуку" }).click();
    await expect(page.getByText("Це той фільм?")).toBeVisible();
  });
});

const SIZES = [
  { width: 834, height: 1194 },
  { width: 1194, height: 834 },
  { width: 1440, height: 900 },
  { width: 2560, height: 1440 },
];

// Багато рядків із довгими назвами: видача довша за екран.
const MANY = searchView({
  groups: [
    {
      heading: "Українською · Glass Moon, Kachur, Pronto, Hurtom, Le Doyen, NewComers",
      rows: Array.from({ length: 12 }, (_, i) => row(i + 1, "4K Dolby Vision", "WEB-DL", { mark: "stream", title: `Dune.Part.Two.2024.2160p.WEB-DL.DDP5.1.Atmos.DV.HDR.H.265-${"GROUP".repeat(8)}${String(i)}` })),
    },
  ],
  best_download: download,
});

const box = async (target: Locator) => {
  const found = await target.boundingBox();
  if (found === null) throw new Error("елемента нема на екрані");
  return found;
};

test.describe("на всю висоту екрана", () => {
  test("видача займає екран, заголовок і «Закрити» не під меню, а вміст прокручується під меню", async ({ page }) => {
    await page.setViewportSize({ width: 1194, height: 834 });
    await mockWall(page, []);
    await openSearch(page, MANY);
    const dialog = results(page);
    const frame = await box(dialog);
    expect([frame.x, frame.y, frame.width, frame.height]).toEqual([0, 0, 1194, 834]);
    const keys = await Promise.all((await menu(page).locator("a, button").all()).map((key) => box(key)));
    const menuBottom = Math.max(...keys.map((key) => key.y + key.height));
    const overlap = (a: { x: number; y: number; width: number; height: number }, b: typeof a) =>
      a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
    const heading = await box(dialog.getByRole("heading", { name: /Дюна/ }));
    expect(heading.y).toBeGreaterThanOrEqual(menuBottom);
    for (const key of keys) {
      expect(overlap(heading, key)).toBe(false);
      expect(overlap(await box(dialog.getByRole("button", { name: "Закрити" })), key)).toBe(false);
    }
    // Прокручується панель праворуч від постера.
    const panel = dialog.locator(".sheet-panel");
    expect(await panel.evaluate((node) => node.scrollHeight > node.clientHeight)).toBe(true);
    const first = line(page, "4K Dolby Vision · WEB-DL").first();
    const before = await box(first);
    await panel.evaluate((node, top) => { node.scrollTop = top; }, before.y);
    await expect.poll(async () => (await box(first)).y).toBeLessThan(menuBottom);
    // Меню лишається на місці над вмістом.
    expect(await box(menu(page).getByRole("link", { name: "Пошук", exact: true }))).toEqual(keys[2]);
  });

  for (const size of SIZES) {
    test(`${String(size.width)}×${String(size.height)}: без горизонтального прокручування`, async ({ page }) => {
      await page.setViewportSize(size);
      await mockWall(page, []);
      await openSearch(page, MANY);
      const wide = await page.evaluate(() => ({
        page: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        dialog: (document.querySelector('[role="dialog"]') as HTMLElement).scrollWidth - (document.querySelector('[role="dialog"]') as HTMLElement).clientWidth,
      }));
      expect(wide).toEqual({ page: 0, dialog: 0 });
    });
  }
});

test.describe("клавіатура й назви", () => {
  test("кожна кнопка видачі має назву, значки — теж", async ({ page }) => {
    await openSearch(page, series({ best_download: download }));
    const names = await results(page).getByRole("button").evaluateAll((nodes) => nodes.map((node) => node.getAttribute("aria-label") ?? node.textContent.trim()));
    expect(names.length).toBeGreaterThanOrEqual(5);
    expect(names.filter((name) => name === "")).toEqual([]);
    expect(names).toEqual(expect.arrayContaining(["Закрити", "Попередній сезон", "Наступний сезон", "Додати сезон 2 до колекції", "Завантажити сезон 2 · 12 ГБ", "Технічні характеристики", "Додати до автопошуку"]));
  });

});

// Поведінка, яка вже була на червоному коміті: тести пройшли б і без коду, тож вони тут, а не в червоних комітах.
test.describe("запобіжники", () => {
  test("роздача вміщається — «Завантажити» ввімкнено, про брак нічого нема", async ({ page }) => {
    await openSearch(page, { ...READY, space_left: 12 * GB });
    const item = line(page, "1080p · BDRip");
    await expect(item.getByRole("button", { name: "Завантажити · 12 ГБ" })).toBeEnabled();
    await expect(item.getByText(/Бракує/)).toHaveCount(0);
  });

  test("залишок не рахували — «Завантажити» ввімкнено", async ({ page }) => {
    await openSearch(page, { ...READY, space_left: null });
    await expect(line(page, "1080p · BDRip").getByRole("button", { name: "Завантажити · 12 ГБ" })).toBeEnabled();
  });

  test("стрім місця не потребує: «Додати до колекції» ввімкнено, хоч місця нема", async ({ page }) => {
    await openSearch(page, { ...READY, space_left: 0 });
    await expect(line(page, "4K Dolby Vision · WEB-DL").getByRole("button", { name: "Додати до колекції" })).toBeEnabled();
  });

  test("активної версії нема — додається одразу, без питання", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/1`, { status: 202, json: { status: "adding" } });
    await openSearch(page);
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await item.getByRole("button", { name: "Додати до колекції" }).click();
    await expect(item.getByRole("alert")).toHaveCount(0);
    await expect.poll(() => bodies(sent)).toEqual([{ action: "stream", confirmed: false }]);
  });

  test("за вибраним тайтлом попередження про текст нема", async ({ page }) => {
    await openSearch(page);
    await expect(results(page).getByText(/Пошук за текстом/)).toHaveCount(0);
  });

  test("Tab доходить до дії рядка, фокус видно, Enter додає роздачу", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/1`, { status: 202, json: { status: "adding" } });
    await openSearch(page);
    let found = false;
    for (let step = 0; step < 12 && !found; step += 1) {
      await page.keyboard.press("Tab");
      found = (await page.locator(":focus").getAttribute("aria-label")) === null && (await page.locator(":focus").textContent()) === "Додати до колекції";
    }
    expect(found).toBe(true);
    const outline = await page.locator(":focus").evaluate((node) => ({ style: getComputedStyle(node).outlineStyle, width: parseFloat(getComputedStyle(node).outlineWidth) }));
    expect(outline.style).not.toBe("none");
    expect(outline.width).toBeGreaterThanOrEqual(2);
    await page.keyboard.press("Enter");
    await expect.poll(() => bodies(sent)).toEqual([{ action: "stream", confirmed: false }]);
  });
});
