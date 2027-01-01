import { expect, test, mockGet } from "./support/test";
import { wallLinks } from "./support/wall";
import { filtersButton, lastFilters, mockFiltered, named, openPanel, panel } from "./support/wall-filters";

test.use({ viewport: { width: 1440, height: 900 } });

const WHOLE = named("Дюна", "Архів", "Сіяч");
const GENRES = ["Action", "Comedy", "Drama", "Science Fiction"];

const genreKeys = (page: Parameters<typeof panel>[0]) => panel(page).getByRole("group", { name: "Жанр" }).getByRole("button");

test("у «Фільтрах» жанри з /board/genres англійською, у порядку сервера (за абеткою)", async ({ page }) => {
  await mockGet(page, "/board/genres", { json: { items: GENRES } });
  await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(3);
  await openPanel(page);
  await expect(genreKeys(page)).toHaveText(GENRES);
});

test("вибрано жанр → genre у запиті, сітка звужена, лічильник застосованих 1", async ({ page }) => {
  await mockGet(page, "/board/genres", { json: { items: GENRES } });
  const requests = await mockFiltered(page, (params) => (params.get("genre") === "Drama" ? WHOLE.slice(0, 1) : WHOLE));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(3);
  const filters = await openPanel(page);
  await filters.getByRole("button", { name: "Drama" }).click();
  await expect(wallLinks(page)).toHaveCount(1);
  await expect(filtersButton(page)).toHaveAccessibleName("Фільтри 1");
  await expect(filters.getByRole("button", { name: "Drama" })).toHaveAttribute("aria-pressed", "true");
  expect(lastFilters(requests)).toEqual({ genre: "Drama", sort: "relevance" });
});

test("назва з пробілом іде в запит точно: «Science Fiction»", async ({ page }) => {
  await mockGet(page, "/board/genres", { json: { items: GENRES } });
  const requests = await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  const filters = await openPanel(page);
  await filters.getByRole("button", { name: "Science Fiction" }).click();
  await expect.poll(() => lastFilters(requests)).toEqual({ genre: "Science Fiction", sort: "relevance" });
});

test("жанр поєднується з типом і роком, лічильник 3", async ({ page }) => {
  await mockGet(page, "/board/genres", { json: { items: GENRES } });
  const requests = await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  const filters = await openPanel(page);
  await filters.getByRole("button", { name: "Серіал" }).click();
  await filters.getByRole("button", { name: "2010-ті" }).click();
  await filters.getByRole("button", { name: "Comedy" }).click();
  await expect(filtersButton(page)).toHaveAccessibleName("Фільтри 3");
  await expect.poll(() => lastFilters(requests)).toEqual({ kind: "tv", period: "2010s", genre: "Comedy", sort: "relevance" });
});

test("повторний клік по вибраному жанру знімає його", async ({ page }) => {
  await mockGet(page, "/board/genres", { json: { items: GENRES } });
  const requests = await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  const filters = await openPanel(page);
  await filters.getByRole("button", { name: "Action" }).click();
  await expect.poll(() => lastFilters(requests)).toEqual({ genre: "Action", sort: "relevance" });
  await filters.getByRole("button", { name: "Action" }).click();
  await expect.poll(() => lastFilters(requests)).toEqual({ sort: "relevance" });
  await expect(filtersButton(page)).toHaveAccessibleName("Фільтри");
});

test("«Скинути» прибирає й жанр", async ({ page }) => {
  await mockGet(page, "/board/genres", { json: { items: GENRES } });
  const requests = await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  const filters = await openPanel(page);
  await filters.getByRole("button", { name: "Фільм" }).click();
  await filters.getByRole("button", { name: "Drama" }).click();
  await expect(filtersButton(page)).toHaveAccessibleName("Фільтри 2");
  await filters.getByRole("button", { name: "Скинути" }).click();
  await expect(filtersButton(page)).toHaveAccessibleName("Фільтри");
  await expect.poll(() => lastFilters(requests)).toEqual({ sort: "relevance" });
  await expect(genreKeys(page).and(page.locator("[aria-pressed=true]"))).toHaveCount(0);
});

test("список жанрів не завантажився → решта фільтрів працює, на місці жанрів пояснення й «Повторити»", async ({ page }) => {
  await mockGet(page, "/board/genres", { status: 500, json: { code: "internal", message: "збій" } });
  const requests = await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(3);
  const filters = await openPanel(page);
  await expect(filters.getByText("Не вдалося завантажити жанри")).toBeVisible();
  await expect(filters.getByRole("button", { name: "Повторити" })).toBeVisible();
  await expect(filters.getByRole("group", { name: "Жанр" })).toHaveCount(0);
  await filters.getByRole("button", { name: "Серіал" }).click();
  await expect(filtersButton(page)).toHaveAccessibleName("Фільтри 1");
  await expect.poll(() => lastFilters(requests)).toEqual({ kind: "tv", sort: "relevance" });
});

test("«Повторити» питає жанри ще раз; вдалося → пояснення зникає, жанри на місці", async ({ page }) => {
  let calls = 0;
  await mockGet(page, "/board/genres", () => {
    calls += 1;
    return calls === 1 ? { status: 500, json: { code: "internal", message: "збій" } } : { json: { items: GENRES } };
  });
  await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  const filters = await openPanel(page);
  await filters.getByRole("button", { name: "Повторити" }).click();
  await expect(genreKeys(page)).toHaveText(GENRES);
  await expect(filters.getByText("Не вдалося завантажити жанри")).toHaveCount(0);
  expect(calls).toBe(2);
});

test("жанрів немає зовсім → поля жанру немає, решта фільтрів на місці", async ({ page }) => {
  await mockGet(page, "/board/genres", { json: { items: [] } });
  await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  const filters = await openPanel(page);
  await expect(filters.getByRole("group", { name: "Тип" })).toBeVisible();
  await expect(filters.getByRole("group", { name: "Жанр" })).toHaveCount(0);
  await expect(filters.getByText("Не вдалося завантажити жанри")).toHaveCount(0);
});
