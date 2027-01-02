import type { Locator, Page } from "@playwright/test";

import { advised, GB, row } from "./support/search";
import { bodies, expect, mockSend, test } from "./support/test";
import { fourK, fullHd, line, openVersions, others, press, READY, recommended, SEARCH, SPEED_OK, withVersions } from "./support/versions";

// «Інші версії», «Технічні характеристики», мови, швидкість (SL-251, «Інші версії та характеристики»).

const THIRD = row(3, "1080p", "WEB-DL", { action: "stream", languages: ["en"], size: 13 * GB, have_mbps: 32, need_mbps: 19 });
const THREE = withVersions([fourK, fullHd, THIRD], advised(1, "stream", SPEED_OK));

const fold = (page: Page) => page.getByRole("button", { name: /^(Інші|Усі) версії/ });
const specsOf = (item: Locator) => item.getByRole("button", { name: "Технічні характеристики" });

async function openOthers(page: Page, view = THREE): Promise<void> {
  await openVersions(page, view);
  await press(fold(page));
}

test.describe("«Інші версії · N»", () => {
  test("згорнуто: лічильник без рекомендованої, версій не видно", async ({ page }) => {
    await openVersions(page, THREE);
    await expect(fold(page)).toHaveText("Інші версії · 2");
    await expect(fold(page)).toHaveAttribute("aria-expanded", "false");
    await expect(line(page, "1080p · BDRip")).toBeHidden();
    await expect(line(page, "1080p · WEB-DL")).toBeHidden();
  });

  test("клік розгортає: видно інші версії, але не рекомендовану", async ({ page }) => {
    await openOthers(page);
    await expect(fold(page)).toHaveAttribute("aria-expanded", "true");
    await expect(line(page, "1080p · BDRip")).toBeVisible();
    await expect(line(page, "1080p · WEB-DL")).toBeVisible();
    await expect(others(page).getByRole("listitem")).toHaveCount(2);
  });

  test("друга клік згортає назад", async ({ page }) => {
    await openOthers(page);
    await press(fold(page));
    await expect(line(page, "1080p · BDRip")).toBeHidden();
  });

  test("рекомендованої нема — усі версії одним списком, розгорнуто, з лічильником", async ({ page }) => {
    await openVersions(page, withVersions([fourK, fullHd], null, { message: "Жодну версію не можна додати зараз." }));
    await expect(fold(page)).toHaveText("Усі версії · 2");
    await expect(fold(page)).toHaveAttribute("aria-expanded", "true");
    await expect(line(page, "4K Dolby Vision · WEB-DL")).toBeVisible();
    await expect(line(page, "1080p · BDRip")).toBeVisible();
    await expect(recommended(page)).toHaveCount(0);
  });

});

test.describe("кожна інша версія", () => {
  test("має свою дію: без завантаження чи «Завантажити · 12 ГБ»", async ({ page }) => {
    await openOthers(page);
    await expect(line(page, "1080p · BDRip").getByRole("button", { name: "Завантажити · 12 ГБ", exact: true })).toBeVisible();
    await expect(line(page, "1080p · WEB-DL").getByRole("button", { name: "Додати до колекції", exact: true })).toBeVisible();
  });

  test("дія не фіолетова: головна кнопка лише одна, в «Рекомендуємо»", async ({ page }) => {
    await openOthers(page);
    await expect(others(page).locator(".btn-primary")).toHaveCount(0);
  });

  test("підпис: «Перегляд без завантаження» чи «Завантаження · 12 ГБ»", async ({ page }) => {
    await openOthers(page);
    await expect(line(page, "1080p · BDRip").getByText("Завантаження · 12 ГБ", { exact: true })).toBeVisible();
    await expect(line(page, "1080p · WEB-DL").getByText("Перегляд без завантаження", { exact: true })).toBeVisible();
  });

  test("заголовок: якість і мови цієї версії", async ({ page }) => {
    await openOthers(page);
    await expect(line(page, "1080p · WEB-DL").getByRole("heading", { level: 3, name: "1080p · англійська" })).toBeVisible();
  });

  test("дія додає саме цю версію", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/2`, { status: 202, json: { status: "adding" } });
    await openOthers(page);
    await press(line(page, "1080p · BDRip").getByRole("button", { name: "Завантажити · 12 ГБ" }));
    await expect.poll(() => bodies(sent)).toEqual([{ action: "download", confirmed: false }]);
  });

  test("натиснуто «Додаю…» лише в цієї версії; решта не міняється", async ({ page }) => {
    await mockSend(page, "POST", `${SEARCH}/rows/2`, { status: 202, json: { status: "adding" } });
    await openOthers(page);
    await press(line(page, "1080p · BDRip").getByRole("button", { name: "Завантажити · 12 ГБ" }));
    await expect(line(page, "1080p · BDRip").getByText("Додається…")).toBeVisible();
    await expect(line(page, "1080p · WEB-DL").getByRole("button", { name: "Додати до колекції" })).toBeEnabled();
    await expect(recommended(page).getByRole("button", { name: "Додати до колекції" })).toBeEnabled();
  });

  test("не вміщається — дія вимкнена, поруч причина й «Ліміти завантажень ↗»", async ({ page }) => {
    await openOthers(page, { ...THREE, space_left: 10 * GB });
    const item = line(page, "1080p · BDRip");
    await expect(item.getByRole("button", { name: "Завантажити · 12 ГБ" })).toBeDisabled();
    await expect(item.getByText("Бракує 2 ГБ. Потрібно 12 ГБ, доступно 10 ГБ", { exact: true })).toBeVisible();
    await expect(item.getByRole("link", { name: "Ліміти завантажень" })).toHaveAttribute("href", "/settings/limits");
  });

  test("інша версія вже в колекції — «У колекції» замість дії", async ({ page }) => {
    const owned = { ...fullHd, added: "✅ вже скачано" };
    await openOthers(page, withVersions([fourK, owned], advised(1, "stream", SPEED_OK)));
    await expect(line(page, "1080p · BDRip").getByText("У колекції", { exact: true })).toBeVisible();
    await expect(line(page, "1080p · BDRip").getByRole("button", { name: /Завантажити/ })).toHaveCount(0);
  });
});

test.describe("«Технічні характеристики»", () => {
  test("згорнуті; розгортаються в кожної версії окремо", async ({ page }) => {
    await openOthers(page);
    const first = line(page, "1080p · BDRip");
    await expect(specsOf(first)).toHaveAttribute("aria-expanded", "false");
    await expect(first.getByText("Джерело й розмір", { exact: true })).toBeHidden();
    await press(specsOf(first));
    await expect(specsOf(first)).toHaveAttribute("aria-expanded", "true");
    await expect(first.getByText("Джерело й розмір", { exact: true })).toBeVisible();
    await expect(line(page, "1080p · WEB-DL").getByText("Джерело й розмір", { exact: true })).toBeHidden();
  });

  test("файл прочитано: якість, джерело з розміром, відео, звук, субтитри, трекер", async ({ page }) => {
    await openVersions(page);
    const card = recommended(page);
    await press(specsOf(card));
    const list = card.getByRole("term");
    await expect(list).toHaveText(["Якість", "Джерело й розмір", "Відео", "Звук", "Субтитри", "Трекер"]);
    const values = card.getByRole("definition");
    await expect(values).toHaveText([
      "4K Dolby Vision",
      "WEB-DL · 24 ГБ",
      "HEVC · 3840 × 2160 · Dolby Vision",
      "Українська 5.1 · Англійська 5.1",
      "Українські",
      "Toloka",
    ]);
  });

  test("файл не прочитано — так і написано, а відео, звук і субтитри не вигадуємо", async ({ page }) => {
    await openOthers(page);
    const item = line(page, "1080p · BDRip");
    await press(specsOf(item));
    await expect(item.getByText("Файл не перевірено", { exact: true })).toBeVisible();
    await expect(item.getByText("Відео", { exact: true })).toHaveCount(0);
    await expect(item.getByText("Джерело й розмір", { exact: true })).toBeVisible();
  });

  test("субтитрів у файлі нема — «Немає», а не порожньо", async ({ page }) => {
    const bare = { ...fullHd, facts: { video: { codec: "H.264", width: 1920, height: 1080, hdr: null }, audio: [], subtitles: [] } };
    await openOthers(page, withVersions([fourK, bare], advised(1, "stream", SPEED_OK)));
    const item = line(page, "1080p · BDRip");
    await press(specsOf(item));
    await expect(item.getByRole("definition").filter({ hasText: "Немає" })).toHaveCount(2);
    await expect(item.getByText("H.264 · 1920 × 1080", { exact: true })).toBeVisible();
  });
});

test.describe("шкала швидкості", () => {
  test("доступна й потрібна швидкість зі шкалою", async ({ page }) => {
    await openVersions(page);
    const card = recommended(page);
    await press(specsOf(card));
    await expect(card.getByText("Доступно 142 Мбіт/с", { exact: true })).toBeVisible();
    await expect(card.getByText("Потрібно 38 Мбіт/с", { exact: true })).toBeVisible();
    await expect(card.getByRole("img", { name: "Шкала швидкості" })).toBeVisible();
  });

  test("шкала в кожної версії, і коли швидкості бракує — позначена", async ({ page }) => {
    await openOthers(page);
    const item = line(page, "1080p · BDRip");
    await press(specsOf(item));
    await expect(item.getByRole("img", { name: "Шкала швидкості" })).toBeVisible();
    await expect(item.locator("i.short")).toHaveCount(1);
  });

  test("швидкість невідома — так і написано, а шкали з нулем нема", async ({ page }) => {
    const unknown = { ...fullHd, have_mbps: null, speed_source: null };
    await openOthers(page, withVersions([fourK, unknown], advised(1, "stream", SPEED_OK)));
    const item = line(page, "1080p · BDRip");
    await press(specsOf(item));
    await expect(item.getByText("Швидкість невідома", { exact: true })).toBeVisible();
    await expect(item.getByRole("img", { name: "Шкала швидкості" })).toHaveCount(0);
    await expect(item.getByText(/^Доступно/)).toHaveCount(0);
  });

  test("швидкість невідома, а потрібна є — «Потрібно 17,9 Мбіт/с» лишається", async ({ page }) => {
    const unknown = { ...fullHd, have_mbps: null, speed_source: null };
    await openOthers(page, withVersions([fourK, unknown], advised(1, "stream", SPEED_OK)));
    const item = line(page, "1080p · BDRip");
    await press(specsOf(item));
    await expect(item.getByText("Потрібно 17,9 Мбіт/с", { exact: true })).toBeVisible();
  });

  test("потрібна швидкість невідома — шкали нема", async ({ page }) => {
    const unknown = { ...fullHd, need_mbps: null };
    await openOthers(page, withVersions([fourK, unknown], advised(1, "stream", SPEED_OK)));
    const item = line(page, "1080p · BDRip");
    await press(specsOf(item));
    await expect(item.getByRole("img", { name: "Шкала швидкості" })).toHaveCount(0);
  });

  test("швидкість лише оцінена за сідерами — це сказано", async ({ page }) => {
    const guessed = { ...fullHd, speed_source: "estimated" as const };
    await openOthers(page, withVersions([fourK, guessed], advised(1, "stream", SPEED_OK)));
    const item = line(page, "1080p · BDRip");
    await press(specsOf(item));
    await expect(item.getByText("Оцінка за сідерами", { exact: true })).toBeVisible();
  });
});

test.describe("мови", () => {
  const likely = { ...fullHd, languages: ["uk"], language_state: "likely" as const };
  const unknown = { ...fullHd, languages: [], language_state: "unknown" as const, page_url: "https://toloka.example/t123" };

  test("`likely` — «за назвою»", async ({ page }) => {
    await openOthers(page, withVersions([fourK, likely], advised(1, "stream", SPEED_OK)));
    await expect(line(page, "1080p · BDRip").getByText("за назвою", { exact: true })).toBeVisible();
  });

  test("`confirmed` — про назву нічого", async ({ page }) => {
    await openOthers(page);
    await expect(sheetText(page, "за назвою")).toHaveCount(0);
  });

  test("`unknown` — «Мови невідомі» й «Опис роздачі ↗» у новій вкладці", async ({ page }) => {
    await openOthers(page, withVersions([fourK, unknown], advised(1, "stream", SPEED_OK)));
    const item = line(page, "1080p · BDRip");
    await expect(item.getByText("Мови невідомі", { exact: true })).toBeVisible();
    const link = item.getByRole("link", { name: "Опис роздачі" });
    await expect(link).toHaveAttribute("href", "https://toloka.example/t123");
    await expect(link).toHaveAttribute("target", "_blank");
    await expect(link).toHaveAttribute("rel", /noopener/);
  });

  test("`unknown` без адреси — «Мови невідомі», а посилання нема", async ({ page }) => {
    await openOthers(page, withVersions([fourK, { ...unknown, page_url: null }], advised(1, "stream", SPEED_OK)));
    const item = line(page, "1080p · BDRip");
    await expect(item.getByText("Мови невідомі", { exact: true })).toBeVisible();
    await expect(item.getByRole("link")).toHaveCount(0);
  });

  test("`unknown` — мов у заголовку нема, але версія лишається з діями", async ({ page }) => {
    await openOthers(page, withVersions([fourK, unknown], advised(1, "stream", SPEED_OK)));
    const item = line(page, "1080p · BDRip");
    await expect(item.getByRole("heading", { level: 3, name: "1080p" })).toBeVisible();
    await expect(item.getByRole("button", { name: "Завантажити · 12 ГБ" })).toBeVisible();
  });

  test("мови відомі — «Опис роздачі» і «Мови невідомі» не показуємо", async ({ page }) => {
    await openOthers(page, withVersions([fourK, { ...fullHd, page_url: "https://toloka.example/t1" }], advised(1, "stream", SPEED_OK)));
    await expect(line(page, "1080p · BDRip").getByRole("link")).toHaveCount(0);
    await expect(line(page, "1080p · BDRip").getByText("Мови невідомі")).toHaveCount(0);
  });
});

const sheetText = (page: Page, text: string) => page.getByRole("dialog").getByText(text, { exact: true });

test("рекомендована версія не дублюється в «Інших версіях»", async ({ page }) => {
  await openOthers(page, READY);
  await expect(others(page).getByRole("heading", { level: 3 })).toHaveText(["1080p · українська"]);
});
