import { group, openSchedule, save, SERIES, time, WAIT, WARNING } from "./support/schedule";
import { expect, test } from "./support/test";
import { mockWall } from "./support/wall";

// «Розклад перевірок» (SL-268): копіювання часу, попередження про близькі часи, наступна перевірка й відлік після збереження.

test.describe("копіювання часу", () => {
  test("час з одного списку копіюється в інший, у першому лишається", async ({ page }) => {
    await openSchedule(page);
    await group(page, WAIT).getByRole("button", { name: `Копіювати 09:00 у «${SERIES}»`, exact: true }).click();
    await expect(time(page, SERIES, 3)).toHaveValue("09:00");
    await expect(time(page, WAIT, 1)).toHaveValue("09:00");
  });

  test("і з нових серій у автопошук", async ({ page }) => {
    await openSchedule(page);
    await group(page, SERIES).getByRole("button", { name: `Копіювати 21:15 у «${WAIT}»`, exact: true }).click();
    await expect(time(page, WAIT, 3)).toHaveValue("21:15");
  });

  test("такий час в іншому списку вже є → копіювати не можна", async ({ page }) => {
    await openSchedule(page);
    await time(page, SERIES, 1).fill("09:00");
    await expect(group(page, WAIT).getByRole("button", { name: `Копіювати 09:00 у «${SERIES}»`, exact: true })).toBeDisabled();
  });

  test("час з помилкою не копіюється", async ({ page }) => {
    await openSchedule(page);
    await time(page, WAIT, 1).fill("25:00");
    await expect(group(page, WAIT).getByRole("button", { name: `Копіювати 25:00 у «${SERIES}»`, exact: true })).toBeDisabled();
  });
});

test.describe("помилки й попередження", () => {


  test("між часами менше 15 хвилин → попередження, зберегти можна", async ({ page }) => {
    await openSchedule(page);
    await expect(group(page, WAIT).getByText(WARNING)).toHaveCount(0);
    await time(page, WAIT, 2).fill("09:10");
    await expect(group(page, WAIT).getByText(WARNING, { exact: true })).toBeVisible();
    await expect(group(page, SERIES).getByText(WARNING)).toHaveCount(0);
    await expect(save(page)).toBeEnabled();
  });


  test("через північ: 23:55 і 00:05 → попередження", async ({ page }) => {
    await openSchedule(page);
    await time(page, SERIES, 1).fill("23:55");
    await time(page, SERIES, 2).fill("00:05");
    await expect(group(page, SERIES).getByText(WARNING, { exact: true })).toBeVisible();
    await expect(save(page)).toBeEnabled();
  });
});

test.describe("наступна перевірка", () => {
  test("під кожним списком — коли наступна перевірка, час із сервера", async ({ page }) => {
    await openSchedule(page);
    await expect(group(page, WAIT).getByText("Наступна перевірка 29.03 о 09:00", { exact: true })).toBeVisible();
    await expect(group(page, SERIES).getByText("Наступна перевірка 29.03 о 21:15", { exact: true })).toBeVisible();
  });

  test("змінили часовий пояс і зберегли → при наступному відкритті підпис новий", async ({ page }) => {
    await mockWall(page, []);
    await openSchedule(page);
    await page.getByRole("combobox", { name: "Часовий пояс" }).selectOption("UTC");
    await expect(group(page, WAIT).getByText("Наступна перевірка 29.03 о 09:00", { exact: true })).toBeVisible();
    await save(page).click();
    await expect(page).not.toHaveURL("/settings/schedule");
    await page.goto("/settings/schedule");
    await expect(group(page, WAIT).getByText("Наступна перевірка 29.03 о 08:00", { exact: true })).toBeVisible();
    await expect(group(page, SERIES).getByText("Наступна перевірка 29.03 о 20:15", { exact: true })).toBeVisible();
  });
});
