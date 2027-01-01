import { expect, test } from "./support/test";
import { items, wallLinks } from "./support/wall";
import { filtersButton, lastFilters, mockFiltered, named, openPanel, panel, pressQuick, quick, sortBox } from "./support/wall-filters";

test.use({ viewport: { width: 1440, height: 900 } });

const WHOLE = named("Дюна", "Архів", "Сіяч");

test("швидкі фільтри: «Усі», «Не переглянуті», «Нові серії», вибраний — натиснутий", async ({ page }) => {
  await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(3);
  await expect(quick(page, "Усі")).toHaveAttribute("aria-pressed", "true");
  await expect(quick(page, "Не переглянуті")).toHaveAttribute("aria-pressed", "false");
  await expect(quick(page, "Нові серії")).toHaveAttribute("aria-pressed", "false");
});

test("«Не переглянуті» → сітка показує те, що дав сервер за quick=unwatched", async ({ page }) => {
  const requests = await mockFiltered(page, (params) => (params.get("quick") === "unwatched" ? WHOLE.slice(0, 1) : WHOLE));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(3);
  await pressQuick(page, "Не переглянуті");
  await expect(wallLinks(page)).toHaveCount(1);
  await expect(wallLinks(page)).toHaveAccessibleName("Дюна Недоступно");
  expect(lastFilters(requests)).toEqual({ quick: "unwatched", sort: "relevance" });
  await expect(quick(page, "Не переглянуті")).toHaveAttribute("aria-pressed", "true");
});

test("«Нові серії» → quick=new_episodes, «Усі» → параметра quick нема", async ({ page }) => {
  const requests = await mockFiltered(page, (params) => (params.get("quick") === "new_episodes" ? WHOLE.slice(1) : WHOLE));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(3);
  await pressQuick(page, "Нові серії");
  await expect(wallLinks(page)).toHaveCount(2);
  expect(lastFilters(requests)).toEqual({ quick: "new_episodes", sort: "relevance" });
  await pressQuick(page, "Усі");
  await expect(wallLinks(page)).toHaveCount(3);
  expect(lastFilters(requests)).toEqual({ sort: "relevance" });
});

test("«Фільтри» → тип, рік виходу, доступність", async ({ page }) => {
  await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(3);
  const filters = await openPanel(page);
  await expect(filters.getByRole("group", { name: "Тип" }).getByRole("button")).toHaveText(["Фільм", "Серіал"]);
  await expect(filters.getByRole("group", { name: "Рік виходу" }).getByRole("button")).toHaveText(["Від 2020", "2010-ті", "2000-ні", "До 2000"]);
  await expect(filters.getByRole("group", { name: "Доступність" }).getByRole("button")).toHaveText(["Готові до перегляду", "Завантажуються", "Помилки", "Недоступні"]);
});

test("вибір типу, року й доступності → параметри запиту, на кнопці «Фільтри» кількість", async ({ page }) => {
  const requests = await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(3);
  await expect(filtersButton(page)).toHaveAccessibleName("Фільтри");
  const filters = await openPanel(page);
  await filters.getByRole("button", { name: "Серіал" }).click();
  await expect(filtersButton(page)).toHaveAccessibleName("Фільтри 1");
  await filters.getByRole("button", { name: "2010-ті" }).click();
  await filters.getByRole("button", { name: "Готові до перегляду" }).click();
  await expect(filtersButton(page)).toHaveAccessibleName("Фільтри 3");
  await expect.poll(() => lastFilters(requests)).toEqual({ kind: "tv", period: "2010s", availability: "ready", sort: "relevance" });
});

test("повторний клик по вибраному знімає його", async ({ page }) => {
  const requests = await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  const filters = await openPanel(page);
  await filters.getByRole("button", { name: "Фільм" }).click();
  await expect.poll(() => lastFilters(requests)).toEqual({ kind: "movie", sort: "relevance" });
  await filters.getByRole("button", { name: "Фільм" }).click();
  await expect.poll(() => lastFilters(requests)).toEqual({ sort: "relevance" });
  await expect(filtersButton(page)).toHaveAccessibleName("Фільтри");
});

test("«Скинути» прибирає всі застосовані фільтри", async ({ page }) => {
  const requests = await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  const filters = await openPanel(page);
  await filters.getByRole("button", { name: "Фільм" }).click();
  await filters.getByRole("button", { name: "До 2000" }).click();
  await filters.getByRole("button", { name: "Помилки" }).click();
  await expect(filtersButton(page)).toHaveAccessibleName("Фільтри 3");
  await filters.getByRole("button", { name: "Скинути" }).click();
  await expect(filtersButton(page)).toHaveAccessibleName("Фільтри");
  await expect.poll(() => lastFilters(requests)).toEqual({ sort: "relevance" });
  await expect(panel(page).getByRole("button", { pressed: true })).toHaveCount(0);
});

test("порядок: п'ять варіантів, типовий — «Спочатку важливе», запит з sort=relevance", async ({ page }) => {
  const requests = await mockFiltered(page, () => WHOLE);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(3);
  await expect(sortBox(page).locator("option")).toHaveText(["Спочатку важливе", "Дата додавання", "Назва", "Рік виходу", "Останній перегляд"]);
  await expect(sortBox(page).locator("option:checked")).toHaveText("Спочатку важливе");
  expect(lastFilters(requests)).toEqual({ sort: "relevance" });
});

const SORTS = [["Дата додавання", "added"], ["Назва", "title"], ["Рік виходу", "year"], ["Останній перегляд", "last_played"]] as const;
for (const [label, value] of SORTS) {
  test(`порядок «${label}» → sort=${value}`, async ({ page }) => {
    const requests = await mockFiltered(page, () => WHOLE);
    await page.goto("/");
    await expect(wallLinks(page)).toHaveCount(3);
    await expect(sortBox(page)).toBeVisible();
    await sortBox(page).selectOption({ label });
    await expect.poll(() => lastFilters(requests)).toEqual({ sort: value });
  });
}

test("немає «Продовжити», «Хочу подивитися» і фільтра жанрів", async ({ page }) => {
  await mockFiltered(page, () => items(3));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(3);
  await openPanel(page);
  await expect(page.getByRole("button", { name: "Продовжити" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Хочу подивитися" })).toHaveCount(0);
  await expect(page.getByRole("group", { name: /Жанр/ })).toHaveCount(0);
});
