import { stopClock } from "./support/page";
import { group, NEW, OLD, openSchedule, save, time, WAIT, WARNING } from "./support/schedule";
import { expect, mockGet, test } from "./support/test";
import { mockPosters } from "./support/wall";
import { entry, LANGUAGES, WAITLIST } from "./support/waitlist";

// «Розклад перевірок» (SL-268), що вже працювало до задачі: помилки часу без збереження й відлік після збереження.

test.describe("помилки й попередження", () => {
  test("час поза 00:00–23:59 → пояснення, зберегти не можна", async ({ page }) => {
    await openSchedule(page);
    await time(page, WAIT, 1).fill("24:00");
    await expect(time(page, WAIT, 1)).toHaveAccessibleDescription("Вкажіть час у форматі ГГ:ХХ, 24 години, наприклад 18:30.");
    await expect(save(page)).toBeDisabled();
  });

  test("дубль → пояснення, зберегти не можна", async ({ page }) => {
    await openSchedule(page);
    await time(page, WAIT, 2).fill("09:00");
    await expect(time(page, WAIT, 2)).toHaveAccessibleDescription("Часи не мають повторюватися.");
    await expect(save(page)).toBeDisabled();
  });

  test("рівно 15 хвилин — попередження нема", async ({ page }) => {
    await openSchedule(page);
    await time(page, WAIT, 2).fill("09:15");
    await expect(time(page, WAIT, 2)).toHaveValue("09:15");
    await expect(group(page, WAIT).getByText(WARNING)).toHaveCount(0);
  });
});

test.describe("відлік на сторінці автопошуку", () => {
  test("після збереження відлік показує новий час", async ({ page }) => {
    await stopClock(page);
    await mockPosters(page);
    await mockGet(page, WAITLIST, { json: { items: [entry()], languages: LANGUAGES } });
    // Годинник тесту — 01:00 UTC: до 01:30 UTC лишилося пів години, до 02:00 UTC — година.
    await openSchedule(page, { start: "/wait", before: { waitlist: "2026-01-01T03:30:00+02:00", series: OLD.series }, after: { waitlist: "2026-01-01T04:00:00+02:00", series: NEW.series } });
    await expect(page.locator("[data-clock]")).toContainText("00:30:00");
    await page.getByRole("button", { name: "Розклад перевірок", exact: true }).click();
    await page.getByRole("combobox", { name: "Часовий пояс" }).selectOption("UTC");
    await save(page).click();
    await expect(page).toHaveURL("/wait");
    await expect(page.locator("[data-clock]")).toContainText("01:00:00");
  });
});
