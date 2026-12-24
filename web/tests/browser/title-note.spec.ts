import type { Page } from "@playwright/test";

import type { Note, TitleCard } from "../../src/title/types";
import { expect, test } from "./support/test";
import { cardOf, mockNote, openTitle } from "./support/title";

async function open(page: Page, card: TitleCard, options: { failures?: number[]; fresh?: Note } = {}) {
  const sent = await mockNote(page, card, options);
  await openTitle(page, card);
  return sent;
}

const field = (page: Page) => page.getByRole("textbox", { name: "Спільна нотатка" });
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const status = (page: Page) => page.getByRole("status");

test.describe("картка: вкладка «Нотатка»", () => {
  test("вкладка «Нотатка» відкрита першою", async ({ page }) => {
    await open(page, cardOf());
    await expect(page.getByRole("tab", { name: "Нотатка" })).toHaveAttribute("aria-selected", "true");
  });

  test("є нотатка → її текст у полі", async ({ page }) => {
    await open(page, cardOf({ note: { text: "Подивимося разом у суботу.", revision: 3 } }));
    await expect(field(page)).toHaveValue("Подивимося разом у суботу.");
  });

  test("нотатки нема → поле порожнє, «Зберегти» і «Стерти» неактивні", async ({ page }) => {
    await open(page, cardOf());
    await expect(field(page)).toHaveValue("");
    await expect(button(page, "Зберегти")).toBeDisabled();
    await expect(button(page, "Стерти")).toBeDisabled();
  });

  test("змінений текст → «Зберегти» надсилає текст і ревізію, що були в картці", async ({ page }) => {
    const { puts } = await open(page, cardOf({ note: { text: "стара", revision: 3 } }));
    await field(page).fill("нова");
    await button(page, "Зберегти").click();
    await expect(status(page)).toHaveText("Спільну нотатку збережено");
    expect(puts).toEqual([{ text: "нова", revision: 3 }]);
    await expect(field(page)).toHaveValue("нова");
  });

  test("друге збереження йде з ревізією з відповіді першого", async ({ page }) => {
    const { puts } = await open(page, cardOf());
    await field(page).fill("перша");
    await button(page, "Зберегти").click();
    await expect(status(page)).toHaveText("Спільну нотатку збережено");
    await field(page).fill("друга");
    await button(page, "Зберегти").click();
    await expect.poll(() => puts.map((put) => put.revision)).toEqual([0, 1]);
  });

  test("текст не змінено → «Зберегти» неактивна", async ({ page }) => {
    await open(page, cardOf({ note: { text: "стара", revision: 1 } }));
    await expect(button(page, "Зберегти")).toBeDisabled();
  });

  test("збій збереження → повідомлення, текст у полі лишається", async ({ page }) => {
    await open(page, cardOf(), { failures: [500] });
    await field(page).fill("моя");
    await button(page, "Зберегти").click();
    await expect(page.getByRole("alert")).toContainText("Не вдалося зберегти нотатку");
    await expect(field(page)).toHaveValue("моя");
  });
});

test.describe("картка: стирання нотатки", () => {
  const withNote = () => cardOf({ note: { text: "перша", revision: 2 } });
  const question = (page: Page) => page.getByRole("dialog", { name: "Стерти спільну нотатку?" });

  test("«Стерти» питає підтвердження й нічого не шле до нього", async ({ page }) => {
    const { puts } = await open(page, withNote());
    await button(page, "Стерти").click();
    await expect(question(page)).toBeVisible();
    expect(puts).toEqual([]);
  });

  test("підтвердження стирає: порожній текст з ревізією картки", async ({ page }) => {
    const { puts } = await open(page, withNote());
    await button(page, "Стерти").click();
    await question(page).getByRole("button", { name: "Стерти", exact: true }).click();
    await expect(status(page)).toHaveText("Нотатку стерто");
    expect(puts).toEqual([{ text: "", revision: 2 }]);
    await expect(field(page)).toHaveValue("");
  });

  test("скасування лишає нотатку й нічого не шле", async ({ page }) => {
    const { puts } = await open(page, withNote());
    await button(page, "Стерти").click();
    await question(page).getByRole("button", { name: "Скасувати" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(puts).toEqual([]);
    await expect(field(page)).toHaveValue("перша");
  });
});

test.describe("картка: конфлікт нотатки", () => {
  const stale = () => cardOf({ note: { text: "початок", revision: 1 } });
  const theirs = { text: "Залишити на неділю", revision: 2 };

  async function conflict(page: Page) {
    const sent = await open(page, stale(), { failures: [409], fresh: theirs });
    await field(page).fill("мій текст");
    await button(page, "Зберегти").click();
    const dialog = page.getByRole("dialog", { name: "Нотатка вже змінилася" });
    await expect(dialog).toBeVisible();
    return { ...sent, dialog };
  }

  test("409 → вікно показує обидва тексти, нотатка не перезаписана", async ({ page }) => {
    const { dialog, puts, reads } = await conflict(page);
    await expect(dialog).toContainText("Новий текст — «Залишити на неділю»");
    await expect(dialog).toContainText("Ваш текст — «мій текст»");
    expect(puts).toHaveLength(1);
    expect(reads).toHaveLength(1);
  });

  test("«Зберегти мій» перезаписує з ревізією, яку людина щойно побачила", async ({ page }) => {
    const { dialog, puts } = await conflict(page);
    await dialog.getByRole("button", { name: "Зберегти мій" }).click();
    await expect(status(page)).toHaveText("Спільну нотатку збережено");
    expect(puts).toEqual([
      { text: "мій текст", revision: 1 },
      { text: "мій текст", revision: 2 },
    ]);
    await expect(field(page)).toHaveValue("мій текст");
  });

  test("«Лишити новий» не перезаписує: у полі чужий текст", async ({ page }) => {
    const { dialog, puts } = await conflict(page);
    await dialog.getByRole("button", { name: "Лишити новий" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(puts).toHaveLength(1);
    await expect(field(page)).toHaveValue("Залишити на неділю");
  });
});
