import { expect, test } from "./support/test";

// Очікуване падіння: якщо тест пройде, сторож непідмінених запитів зламаний.
test.fail("запит до непідміненого API → тест падає", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("alert")).toBeVisible();
});
