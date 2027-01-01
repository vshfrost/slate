import { expect, test } from "./support/test";
import { items, wallLinks } from "./support/wall";
import { mockFiltered } from "./support/wall-filters";

test.use({ viewport: { width: 1024, height: 600 } });

test("стрілка за краєм сітки фокус не губить", async ({ page }) => {
  await mockFiltered(page, () => items(6));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(6);
  await wallLinks(page).nth(0).focus();
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("ArrowUp");
  await expect(wallLinks(page).nth(0)).toBeFocused();
  await wallLinks(page).nth(5).focus();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("ArrowRight");
  await expect(wallLinks(page).nth(5)).toBeFocused();
});


test("порожня колекція → «Тут поки нічого немає», без фільтрів і «Скинути»", async ({ page }) => {
  await mockFiltered(page, () => []);
  await page.goto("/");
  await expect(page.getByRole("status")).toHaveText("Тут поки нічого немає");
  await expect(page.getByRole("button", { name: "Скинути" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^Фільтри/ })).toHaveCount(0);
});

