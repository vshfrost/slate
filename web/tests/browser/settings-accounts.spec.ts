import type { Page } from "@playwright/test";

import { ACCOUNTS_ADDRESS, openCabinet, openSettings, sectionIndex, sectionLink } from "./support/account";
import { expect, mockGet, test } from "./support/test";
import { mockWall } from "./support/wall";

// Розділ «Акаунти»: один спільний акаунт, створений автоматично. Адреси решти розділів — settings-addresses.spec.ts, шестерня — settings-gear.spec.ts.

const heading = (page: Page) => page.getByRole("heading", { level: 2, name: "Акаунти", exact: true });
const list = (page: Page) => page.getByRole("list", { name: "Акаунти", exact: true });

test("/settings/accounts показує «Спільний» із заголовком «Акаунти», оновлення сторінки лишає розділ", async ({ page }) => {
  await openCabinet(page, { at: ACCOUNTS_ADDRESS });
  await expect(heading(page)).toBeVisible();
  await expect(list(page).getByRole("listitem")).toHaveText(["Спільний"]);
  await expect(sectionLink(page, "Акаунти")).toHaveAttribute("aria-current", "page");
  await page.reload();
  await expect(heading(page)).toBeVisible();
  await expect(page).toHaveURL(ACCOUNTS_ADDRESS);
  await expect(list(page).getByRole("listitem")).toHaveText(["Спільний"]);
});

test("акаунти беруться з відповіді сервера, а не вписані в екран", async ({ page }) => {
  await mockGet(page, "/board/viewers", { json: { items: [{ id: "a1", name: "Власник" }] } });
  await openCabinet(page, { at: ACCOUNTS_ADDRESS });
  await expect(list(page).getByRole("listitem")).toHaveText(["Власник"]);
});

test("кнопок додавання, перемикання й входу нема: у розділі немає ні кнопок, ні посилань, ні полів", async ({ page }) => {
  await openCabinet(page, { at: ACCOUNTS_ADDRESS });
  await expect(heading(page)).toBeVisible();
  // Сам розділ, без меню розділів ліворуч: воно лежить у тому самому `main`.
  const section = page.getByRole("region", { name: "Акаунти", exact: true });
  await expect(section.getByRole("button")).toHaveCount(0);
  await expect(section.getByRole("link")).toHaveCount(0);
  await expect(section.getByRole("textbox")).toHaveCount(0);
  await expect(section.getByText(/Додати|Перемкнути|Увійти|Вийти/)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Зберегти й повернутися", exact: true })).toHaveCount(0);
});

test("меню розділів: «Акаунти» — перше посилання, з адресою з контракту", async ({ page }) => {
  await openCabinet(page, { at: "/settings/languages" });
  await expect(sectionIndex(page).getByRole("link").first()).toHaveText("Акаунти");
  await expect(sectionLink(page, "Акаунти")).toHaveAttribute("href", ACCOUNTS_ADDRESS);
});

test("перехід між «Акаунти» й іншим розділом: позначений лише відкритий", async ({ page }) => {
  await openCabinet(page, { at: "/settings/languages" });
  await openSettings(page, "Акаунти");
  await expect(list(page).getByRole("listitem")).toHaveText(["Спільний"]);
  await openSettings(page, "Сервіси");
  await expect(sectionLink(page, "Акаунти")).not.toHaveAttribute("aria-current", "page");
});

test("колекція → шестерня → «Акаунти»: у розділі видно «Спільний»", async ({ page }) => {
  await mockWall(page, []);
  await openCabinet(page, { at: "/" });
  await page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Налаштування", exact: true }).click();
  await expect(page).toHaveURL(ACCOUNTS_ADDRESS);
  await expect(heading(page)).toBeVisible();
  await expect(list(page).getByRole("listitem")).toHaveText(["Спільний"]);
});

test("збій читання акаунтів: пояснення й «Повторити», після повтору список з'являється", async ({ page }) => {
  let calls = 0;
  await mockGet(page, "/board/viewers", () => {
    calls += 1;
    return calls === 1 ? { status: 503, json: { code: "unavailable", message: "Недоступно" } } : { json: { items: [{ id: "a1", name: "Спільний" }] } };
  });
  await openCabinet(page, { at: ACCOUNTS_ADDRESS });
  await expect(page.getByRole("alert")).toHaveText(/Не вдалося завантажити акаунти/);
  await page.getByRole("button", { name: "Повторити", exact: true }).click();
  await expect(list(page).getByRole("listitem")).toHaveText(["Спільний"]);
});
