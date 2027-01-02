import { advised, GB, row, searchView } from "./support/search";
import { bodies, expect, mockSend, test, type Reply } from "./support/test";
import { fourK, fullHd, openVersions, press, pressTwice, READY, recommended, SEARCH, series, sheet, SPEED_OK, withVersions } from "./support/versions";

// Екран версій: перебіг пошуку, картка «Рекомендуємо», її головна кнопка й дії (SL-251, «Рекомендація й дії»).

const ADD = `${SEARCH}/rows`;

test.describe("перебіг пошуку", () => {
  test("поки шукаємо — «Шукаю»", async ({ page }) => {
    await openVersions(page, searchView({ status: "searching", checked: 0, total: 0 }));
    await expect(sheet(page).getByRole("status")).toHaveText("Шукаю");
  });

  test("далі — «Перевірено 3 з 8» і смуга за часткою", async ({ page }) => {
    await openVersions(page, { ...READY, status: "checking", checked: 3, total: 8, recommendation: null });
    await expect(sheet(page).getByText("Перевірено 3 з 8", { exact: true })).toBeVisible();
    await expect(sheet(page).getByRole("progressbar", { name: "Перевірено" })).toHaveAttribute("aria-valuenow", "38");
  });

});

test.describe("«Рекомендуємо»", () => {
  test("заголовок: якість і мови, далі причина від сервера", async ({ page }) => {
    await openVersions(page);
    const card = recommended(page);
    await expect(card.getByText("Рекомендуємо", { exact: true })).toBeVisible();
    await expect(card.getByRole("heading", { level: 2, name: "4K Dolby Vision · українська та англійська" })).toBeVisible();
    await expect(card.getByText(SPEED_OK, { exact: true })).toBeVisible();
  });

  test("одна мова — без «та»", async ({ page }) => {
    const only = { ...fourK, languages: ["uk"] };
    await openVersions(page, withVersions([only], advised(1, "stream", SPEED_OK)));
    await expect(recommended(page).getByRole("heading", { level: 2, name: "4K Dolby Vision · українська" })).toBeVisible();
  });

  test("серіал: повний сезон видно в картці", async ({ page }) => {
    const whole = { ...fourK, episodes: { have: 10, total: 10, source: "files" as const } };
    await openVersions(page, series({ versions: [whole], recommendation: advised(1, "stream", SPEED_OK) }));
    await expect(recommended(page).getByText("Повний сезон · 10 серій", { exact: true })).toBeVisible();
  });

  test("серіал: неповний сезон — скільки серій із скількох", async ({ page }) => {
    const part = { ...fourK, episodes: { have: 6, total: 10, source: "files" as const } };
    await openVersions(page, series({ versions: [part], recommendation: advised(1, "stream", SPEED_OK) }));
    await expect(recommended(page).getByText("Неповний сезон · 6 із 10 серій", { exact: true })).toBeVisible();
  });

  test("серіал: кількість серій у сезоні невідома — лише скільки є", async ({ page }) => {
    const part = { ...fourK, episodes: { have: 6, total: null, source: "name" as const } };
    await openVersions(page, series({ versions: [part], recommendation: advised(1, "stream", SPEED_OK) }));
    await expect(recommended(page).getByText("Неповний сезон · 6 серій", { exact: true })).toBeVisible();
  });


  test("головна кнопка одна на весь екран: фіолетова, в картці «Рекомендуємо»", async ({ page }) => {
    await openVersions(page);
    await expect(sheet(page).locator(".btn-primary")).toHaveCount(1);
    await expect(recommended(page).locator(".btn-primary")).toHaveCount(1);
  });
});

test.describe("текст головної кнопки", () => {
  test("фільм, без завантаження — «Додати до колекції»", async ({ page }) => {
    await openVersions(page);
    await expect(recommended(page).getByRole("button", { name: "Додати до колекції", exact: true })).toBeVisible();
  });

  test("фільм, завантаження — «Завантажити · 24 ГБ»", async ({ page }) => {
    const big = { ...fourK, action: "download" as const };
    await openVersions(page, withVersions([big], advised(1, "download", "Краще спершу завантажити, близько 5 год.")));
    await expect(recommended(page).getByRole("button", { name: "Завантажити · 24 ГБ", exact: true })).toBeVisible();
  });

  test("розмір із десятковою — через кому", async ({ page }) => {
    const big = { ...fourK, action: "download" as const, size: 24.9 * GB };
    await openVersions(page, withVersions([big], advised(1, "download", "Краще спершу завантажити.")));
    await expect(recommended(page).getByRole("button", { name: "Завантажити · 24,9 ГБ", exact: true })).toBeVisible();
  });

  test("серіал, без завантаження — із сезоном", async ({ page }) => {
    await openVersions(page, series({ versions: [fourK], recommendation: advised(1, "stream", SPEED_OK) }));
    await expect(recommended(page).getByRole("button", { name: "Додати сезон 2 до колекції", exact: true })).toBeVisible();
  });

  test("серіал, завантаження — із сезоном і розміром", async ({ page }) => {
    const big = { ...fourK, action: "download" as const };
    await openVersions(page, series({ versions: [big], recommendation: advised(1, "download", "Краще спершу завантажити.") }));
    await expect(recommended(page).getByRole("button", { name: "Завантажити сезон 2 · 24 ГБ", exact: true })).toBeVisible();
  });

  test("рекомендує сервер: версія за `n`, не перша в списку", async ({ page }) => {
    await openVersions(page, withVersions([fourK, fullHd], advised(2, "download", "Краще спершу завантажити, близько 5 год.")));
    await expect(recommended(page).getByRole("heading", { level: 2, name: "1080p · українська" })).toBeVisible();
    await expect(recommended(page).getByRole("button", { name: "Завантажити · 12 ГБ" })).toBeVisible();
  });
});

test.describe("є краща, але неможлива", () => {
  const blocked = row(3, "4K HDR10", "Blu-ray", { action: "download", size: 60 * GB, have_mbps: 20, need_mbps: 60 });

  test("бракує місця — «Є 4K, але бракує 12 ГБ»", async ({ page }) => {
    const better = { n: 3, reason_code: "no_space" as const, reason: "Бракує місця: потрібно ще 12 ГБ.", missing_bytes: 12 * GB };
    await openVersions(page, withVersions([fourK, blocked], advised(1, "stream", SPEED_OK, better)));
    await expect(recommended(page).getByText("Є 4K, але бракує 12 ГБ", { exact: true })).toBeVisible();
  });

  test("завантаження недоступне — «Є 4K, але завантаження недоступне»", async ({ page }) => {
    const better = { n: 3, reason_code: "downloads_down" as const, reason: "Завантаження недоступне: qBittorrent не відповідає.", missing_bytes: null };
    await openVersions(page, withVersions([fourK, blocked], advised(1, "stream", SPEED_OK, better)));
    await expect(recommended(page).getByText("Є 4K, але завантаження недоступне", { exact: true })).toBeVisible();
  });

  test("файл не прочитано — «Є 4K, але файл не вдалося перевірити»", async ({ page }) => {
    const better = { n: 3, reason_code: "unread" as const, reason: "Файл не вдалося перевірити.", missing_bytes: null };
    await openVersions(page, withVersions([fourK, blocked], advised(1, "stream", SPEED_OK, better)));
    await expect(recommended(page).getByText("Є 4K, але файл не вдалося перевірити", { exact: true })).toBeVisible();
  });

  test("краща версія не в списку — без якості: «Є краща версія, але бракує 12 ГБ»", async ({ page }) => {
    const better = { n: 9, reason_code: "no_space" as const, reason: "Бракує місця: потрібно ще 12 ГБ.", missing_bytes: 12 * GB };
    await openVersions(page, withVersions([fourK], advised(1, "stream", SPEED_OK, better)));
    await expect(recommended(page).getByText("Є краща версія, але бракує 12 ГБ", { exact: true })).toBeVisible();
  });

});

test.describe("додавання", () => {
  test("кнопка шле дію версії без підтверджень", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${ADD}/1`, { status: 202, json: { status: "adding" } });
    await openVersions(page);
    await press(recommended(page).getByRole("button", { name: "Додати до колекції" }));
    await expect.poll(() => bodies(sent)).toEqual([{ action: "stream", confirmed: false }]);
  });

  test("рекомендовано завантаження — шле `download`", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${ADD}/2`, { status: 202, json: { status: "adding" } });
    await openVersions(page, withVersions([fourK, fullHd], advised(2, "download", "Краще спершу завантажити.")));
    await press(recommended(page).getByRole("button", { name: "Завантажити · 12 ГБ" }));
    await expect.poll(() => bodies(sent)).toEqual([{ action: "download", confirmed: false }]);
  });

  test("натиснуто — «Додаю…», кнопки нема, а запит один, скільки б не тиснули", async ({ page }) => {
    let release: (reply: Reply) => void = () => undefined;
    const held = new Promise<Reply>((resolve) => { release = resolve; });
    const sent = await mockSend(page, "POST", `${ADD}/1`, () => held);
    await openVersions(page);
    const button = recommended(page).getByRole("button", { name: "Додати до колекції" });
    await pressTwice(button);
    await expect(recommended(page).getByText("Додаю…", { exact: true })).toBeVisible();
    await expect(button).toHaveCount(0);
    expect(sent).toHaveLength(1);
    release({ status: 202, json: { status: "adding" } });
    await expect(recommended(page).getByText("Додається…", { exact: true })).toBeVisible();
    expect(sent).toHaveLength(1);
  });

  test("сервер каже, що версія вже є — «У колекції», а не «Додається»", async ({ page }) => {
    await mockSend(page, "POST", `${ADD}/1`, { json: { status: "already", added: "✅ вже на стрімі" } });
    await openVersions(page);
    await press(recommended(page).getByRole("button", { name: "Додати до колекції" }));
    await expect(recommended(page).getByText("У колекції", { exact: true })).toBeVisible();
    await expect(recommended(page).getByText("вже на стрімі", { exact: true })).toBeVisible();
    await expect(recommended(page).getByText(/Додається|Додаю/)).toHaveCount(0);
    await expect(recommended(page).getByRole("button", { name: "Додати до колекції" })).toHaveCount(0);
  });

  test("версія вже в колекції (`added`) — «У колекції» замість кнопки", async ({ page }) => {
    const owned = { ...fourK, added: "✅ вже на стрімі" };
    await openVersions(page, withVersions([owned], advised(1, "stream", SPEED_OK)));
    await expect(recommended(page).getByText("У колекції", { exact: true })).toBeVisible();
    await expect(recommended(page).getByRole("button", { name: "Додати до колекції" })).toHaveCount(0);
  });

  test("збій додавання — текст помилки, кнопка знову є", async ({ page }) => {
    await mockSend(page, "POST", `${ADD}/1`, { status: 500, json: { code: "failed", message: "Не вдалося додати: сервер не відповів" } });
    await openVersions(page);
    await press(recommended(page).getByRole("button", { name: "Додати до колекції" }));
    await expect(recommended(page).getByRole("alert")).toHaveText("Не вдалося додати: сервер не відповів");
    await expect(recommended(page).getByRole("button", { name: "Додати до колекції" })).toBeEnabled();
  });
});

test.describe("місце і qBittorrent", () => {
  const download = { ...fourK, action: "download" as const, size: 12 * GB };
  const view = (patch = {}) => withVersions([download], advised(1, "download", "Краще спершу завантажити."), patch);

  test("не вміщається — кнопка вимкнена, поруч причина й «Ліміти завантажень ↗»", async ({ page }) => {
    await openVersions(page, view({ space_left: 10 * GB }));
    const card = recommended(page);
    await expect(card.getByRole("button", { name: "Завантажити · 12 ГБ" })).toBeDisabled();
    await expect(card.getByText("Бракує 2 ГБ. Потрібно 12 ГБ, доступно 10 ГБ", { exact: true })).toBeVisible();
    await expect(card.getByRole("link", { name: "Ліміти завантажень" })).toHaveAttribute("href", "/settings/limits");
  });

  test("qBittorrent мовчить — кнопка вимкнена, причина й посилання", async ({ page }) => {
    const better = { n: 1, reason_code: "downloads_down" as const, reason: "Завантаження недоступне: qBittorrent не відповідає.", missing_bytes: null };
    await openVersions(page, withVersions([download], advised(1, "download", "Краще спершу завантажити.", better)));
    const card = recommended(page);
    await expect(card.getByRole("button", { name: "Завантажити · 12 ГБ" })).toBeDisabled();
    await expect(card.getByText("Завантаження недоступне: qBittorrent не відповідає.", { exact: true })).toBeVisible();
    await expect(card.getByRole("link", { name: "Ліміти завантажень" })).toHaveAttribute("href", "/settings/limits");
  });

  test("місця вистачає — кнопка жива, про ліміти нічого нема", async ({ page }) => {
    await openVersions(page, view({ space_left: 12 * GB }));
    await expect(recommended(page).getByRole("button", { name: "Завантажити · 12 ГБ" })).toBeEnabled();
    await expect(recommended(page).getByRole("link", { name: "Ліміти завантажень" })).toHaveCount(0);
  });

  test("місце не рахували — кнопка жива", async ({ page }) => {
    await openVersions(page, view({ space_left: null }));
    await expect(recommended(page).getByRole("button", { name: "Завантажити · 12 ГБ" })).toBeEnabled();
  });

  test("без завантаження місця не треба: кнопка жива, хоч місця нема", async ({ page }) => {
    await openVersions(page, { ...READY, space_left: 0 });
    await expect(recommended(page).getByRole("button", { name: "Додати до колекції" })).toBeEnabled();
  });
});

test.describe("підтвердження", () => {
  const slow = row(1, "4K Dolby Vision", "WEB-DL", { action: "stream", warning: "Можливі паузи: запас швидкості невеликий", languages: ["uk"] });
  const pauses = withVersions([slow], advised(1, "stream", "Можна дивитися без повного завантаження."));

  test("може гальмувати — на місці «Можливі паузи. Усе одно додати?» і дві кнопки", async ({ page }) => {
    let first = true;
    const sent = await mockSend(page, "POST", `${ADD}/1`, () => {
      const answer: Reply = first ? { status: 409, json: { code: "needs_confirmation", message: "Порада не стрім. Додати все одно?" } } : { status: 202, json: { status: "adding" } };
      first = false;
      return answer;
    });
    await openVersions(page, pauses);
    const card = recommended(page);
    await press(card.getByRole("button", { name: "Додати до колекції" }));
    await expect(card.getByRole("alert")).toHaveText("Можливі паузи. Усе одно додати?");
    await expect(card.getByRole("button", { name: "Додати все одно" })).toBeVisible();
    await expect(card.getByRole("button", { name: "Скасувати" })).toBeVisible();
    await press(card.getByRole("button", { name: "Додати все одно" }));
    await expect(card.getByText("Додається…")).toBeVisible();
    await expect.poll(() => bodies(sent)).toEqual([
      { action: "stream", confirmed: false },
      { action: "stream", confirmed: true },
    ]);
  });

  test("без попередження про паузи — питання сервера як є", async ({ page }) => {
    await mockSend(page, "POST", `${ADD}/1`, { status: 409, json: { code: "needs_confirmation", message: "Порада — завантажити. Додати все одно?" } });
    await openVersions(page);
    await press(recommended(page).getByRole("button", { name: "Додати до колекції" }));
    await expect(recommended(page).getByRole("alert")).toHaveText("Порада — завантажити. Додати все одно?");
  });

  test("«Скасувати» нічого не шле й вертає кнопку", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${ADD}/1`, { status: 409, json: { code: "needs_confirmation", message: "Додати все одно?" } });
    await openVersions(page, pauses);
    const card = recommended(page);
    await press(card.getByRole("button", { name: "Додати до колекції" }));
    await press(card.getByRole("button", { name: "Скасувати" }));
    await expect(card.getByRole("button", { name: "Додати до колекції" })).toBeVisible();
    expect(sent).toHaveLength(1);
  });
});

test.describe("заміна поточної версії", () => {
  const onTv = { ...READY, on_tv: { hint: "Уже на телевізорі" } };

  test("на телевізорі вже є версія — біля кнопки написано, що нова її замінить", async ({ page }) => {
    await openVersions(page, onTv);
    await expect(recommended(page).getByText("Замінить поточну версію", { exact: true })).toBeVisible();
  });


  test("натиснуто — спершу питання, запиту ще нема; «Замінити» додає", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${ADD}/1`, { status: 202, json: { status: "adding" } });
    await openVersions(page, onTv);
    const card = recommended(page);
    await press(card.getByRole("button", { name: "Додати до колекції" }));
    await expect(card.getByRole("alert")).toContainText("Замінити поточну версію на телевізорі?");
    expect(sent).toHaveLength(0);
    await press(card.getByRole("button", { name: "Замінити" }));
    await expect.poll(() => bodies(sent)).toEqual([{ action: "stream", confirmed: false }]);
  });

  test("для завантаженої версії сервер каже, що зникне, — це видно, а «Замінити» шле `replace_confirmed`", async ({ page }) => {
    let first = true;
    const sent = await mockSend(page, "POST", `${ADD}/1`, () => {
      const answer: Reply = first
        ? { status: 409, json: { code: "needs_replace_confirmation", message: "Стрім видалить завантажену версію 1080p (12 ГБ) з диска." } }
        : { status: 202, json: { status: "adding" } };
      first = false;
      return answer;
    });
    await openVersions(page);
    const card = recommended(page);
    await press(card.getByRole("button", { name: "Додати до колекції" }));
    await expect(card.getByRole("alert")).toHaveText("Стрім видалить завантажену версію 1080p (12 ГБ) з диска.");
    await press(card.getByRole("button", { name: "Замінити" }));
    await expect.poll(() => bodies(sent)).toEqual([
      { action: "stream", confirmed: false },
      { action: "stream", confirmed: false, replace_confirmed: true },
    ]);
  });
});

test.describe("замір застарів", () => {
  test("швидкості вже бракує (`speed_dropped`) — пояснення й «Завантажити», що шле `download`", async ({ page }) => {
    let first = true;
    const sent = await mockSend(page, "POST", `${ADD}/1`, () => {
      const answer: Reply = first
        ? { status: 409, json: { code: "speed_dropped", message: "Швидкість впала, без завантаження не вийде." } }
        : { status: 202, json: { status: "adding" } };
      first = false;
      return answer;
    });
    await openVersions(page);
    const card = recommended(page);
    await press(card.getByRole("button", { name: "Додати до колекції" }));
    await expect(card.getByRole("alert")).toHaveText("Швидкість впала, без завантаження не вийде.");
    await expect(card.getByRole("button", { name: "Додати до колекції" })).toHaveCount(0);
    await press(card.getByRole("button", { name: "Завантажити · 24 ГБ" }));
    await expect.poll(() => bodies(sent)).toEqual([
      { action: "stream", confirmed: false },
      { action: "download", confirmed: false },
    ]);
  });

  test("швидкості вже бракує, а місця нема — «Завантажити» вимкнено", async ({ page }) => {
    await mockSend(page, "POST", `${ADD}/1`, { status: 409, json: { code: "speed_dropped", message: "Швидкість впала." } });
    await openVersions(page, { ...READY, space_left: 10 * GB });
    const card = recommended(page);
    await press(card.getByRole("button", { name: "Додати до колекції" }));
    await expect(card.getByRole("button", { name: "Завантажити · 24 ГБ" })).toBeDisabled();
  });
});
