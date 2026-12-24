import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { routes } from "../src/routes";

const json = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const SAVED = {
  disabled_trackers: ["Rutracker"],
  wait_times: ["09:00", "18:00"],
  series_times: ["08:00", "21:15"],
  timezone: "Europe/Warsaw",
  remux: true,
  remux_dv: false,
  download_limit_gb: 70,
  tv_dolby_vision: true,
  tv_max_mbps: 150,
  languages: ["uk", "ru"],
  min_quality: "1080p",
  screeners: false,
};

const account = () => ({
  version: "1.4.2",
  services: [{ id: "jellyfin", name: "Jellyfin", description: "Дивитися фільми.", url: "http://192.168.1.20:8096" }],
  prowlarr: { available: true, command: null },
  qbittorrent: { available: true, command: null },
  disk: null,
  telegram: { connected: false, group: null, bot: null, command: "slate setup telegram" },
  settings: SAVED,
  problems: [],
});

type Form = { revision: string; settings: typeof SAVED; trackers: string[] | null };
const form = (extra: Partial<Form> = {}): Form => ({ revision: "r1", settings: SAVED, trackers: ["Rutracker", "Toloka", "Кінохвиля"], ...extra });

type Sent = { method: string; url: string; body: unknown };

// Мережа — межа: підміняється лише fetch. `put` — відповіді на збереження по черзі, `reads` — відповіді на читання форми.
function setup({ reads = [form()], put = [] }: { reads?: (Form | Response)[]; put?: Response[] } = {}) {
  const calls: Sent[] = [];
  const reading = [...reads];
  const saving = [...put];
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const body: unknown = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
      calls.push({ method, url: input, body });
      if (input === "/board/account") return Promise.resolve(json(account()));
      if (input === "/board/settings" && method === "GET") {
        const next = reading.length > 1 ? reading.shift() : reading[0];
        return Promise.resolve(next instanceof Response ? next : json(next));
      }
      if (input === "/board/settings" && method === "PUT") return Promise.resolve(saving.shift() ?? json(form()));
      return Promise.resolve(new Response(null, { status: 204 }));
    }),
  );
  render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/account"] })} />);
  return { calls, puts: () => calls.filter((call) => call.method === "PUT") };
}

const edit = async () => {
  await userEvent.click(await screen.findByRole("button", { name: "Редагувати" }));
  return within(await screen.findByRole("dialog", { name: "Пошук і перегляд" }));
};
const fact = (label: string) => screen.getByText(label, { selector: "dt" }).nextElementSibling;
const WAIT = ["Лист очікування · перевірка 1", "Лист очікування · перевірка 2"];
const SERIES = ["Нові серії · перевірка 1", "Нові серії · перевірка 2"];
const LIMIT = "Ліміт скачувань, ГБ";
const TV_DV = "Телевізор показує Dolby Vision";
const TV_MBPS = "Найбільший бітрейт телевізора, Мбіт/с";
const LANGS = "Мови пошуку";
const NEW_LANG = "Нова мова";
const QUALITY = "Найнижча якість";
const SCREENERS = "Шукати екранки";
const shownLanguages = () => within(screen.getByRole("list", { name: LANGS })).getAllByRole("listitem").map((item) => item.textContent);
const type = (label: string, value: string) => {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
};

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("форма налаштувань", () => {
  it("«Редагувати» → трекери, часи листа й серій, часовий пояс, ремукс і Dolby Vision з чинними значеннями", async () => {
    setup({ reads: [form({ settings: { ...SAVED, remux_dv: true } })] });
    const dialog = await edit();
    expect(dialog.getByRole("checkbox", { name: "Rutracker" })).not.toBeChecked();
    expect(dialog.getByRole("checkbox", { name: "Toloka" })).toBeChecked();
    expect(dialog.getByRole("checkbox", { name: "Кінохвиля" })).toBeChecked();
    expect(dialog.getByLabelText(WAIT[0] ?? "")).toHaveValue("09:00");
    expect(dialog.getByLabelText(WAIT[1] ?? "")).toHaveValue("18:00");
    expect(dialog.getByLabelText(SERIES[0] ?? "")).toHaveValue("08:00");
    expect(dialog.getByLabelText(SERIES[1] ?? "")).toHaveValue("21:15");
    expect(dialog.getByRole("combobox", { name: "Часовий пояс" })).toHaveValue("Europe/Warsaw");
    expect(dialog.getByRole("checkbox", { name: "Автоматичний ремукс після скачування" })).toBeChecked();
    expect(dialog.getByRole("checkbox", { name: "Перетворювати Dolby Vision P7 на P8.1" })).toBeChecked();
  });

  it("ліміт місця й профіль телевізора — з чинними значеннями", async () => {
    setup({ reads: [form({ settings: { ...SAVED, download_limit_gb: 120, tv_dolby_vision: false, tv_max_mbps: 80 } })] });
    const dialog = await edit();
    expect(dialog.getByLabelText(LIMIT)).toHaveValue("120");
    expect(dialog.getByRole("checkbox", { name: TV_DV })).not.toBeChecked();
    expect(dialog.getByLabelText(TV_MBPS)).toHaveValue("80");
  });

  it("форма читає чинні значення з сервера, а не з уже показаної сторінки", async () => {
    const { calls } = setup();
    await edit();
    expect(calls.filter((call) => call.url === "/board/settings" && call.method === "GET")).toHaveLength(1);
  });

  it("часовий пояс, якого нема в короткому переліку, лишається вибраним", async () => {
    setup({ reads: [form({ settings: { ...SAVED, timezone: "Asia/Tokyo" } })] });
    const dialog = await edit();
    expect(dialog.getByRole("combobox", { name: "Часовий пояс" })).toHaveValue("Asia/Tokyo");
  });

  it("«Зберегти» → запит із новими значеннями й ревізією, вікно закрито, кабінет показує нове", async () => {
    const saved = { ...SAVED, disabled_trackers: ["Toloka"], wait_times: ["07:30", "19:00"], timezone: "UTC", remux_dv: true };
    const { puts } = setup({ put: [json(form({ revision: "r2", settings: saved }))] });
    const dialog = await edit();
    await userEvent.click(dialog.getByRole("checkbox", { name: "Rutracker" }));
    await userEvent.click(dialog.getByRole("checkbox", { name: "Toloka" }));
    type(WAIT[0] ?? "", "07:30");
    type(WAIT[1] ?? "", "19:00");
    await userEvent.selectOptions(dialog.getByRole("combobox", { name: "Часовий пояс" }), "UTC");
    await userEvent.click(dialog.getByRole("checkbox", { name: "Перетворювати Dolby Vision P7 на P8.1" }));
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));

    await waitFor(() => { expect(screen.queryByRole("dialog")).toBeNull(); });
    expect(puts()).toHaveLength(1);
    expect(puts()[0]?.body).toEqual({
      revision: "r1",
      disabled_trackers: ["Toloka"],
      wait_times: ["07:30", "19:00"],
      series_times: ["08:00", "21:15"],
      timezone: "UTC",
      remux: true,
      remux_dv: true,
      download_limit_gb: 70,
      tv_dolby_vision: true,
      tv_max_mbps: 150,
      languages: ["uk", "ru"],
      min_quality: "1080p",
      screeners: false,
    });
    expect(fact("Вимкнені трекери")).toHaveTextContent("Toloka");
    expect(fact("Лист очікування")).toHaveTextContent("Щодня о 07:30 і 19:00");
    expect(fact("Часовий пояс")).toHaveTextContent("UTC");
    expect(fact("Dolby Vision")).toHaveTextContent("Перетворення P7 → P8.1 увімкнено");
  });

  it("після збереження наступна правка йде з новою ревізією", async () => {
    const { puts } = setup({
      reads: [form(), form({ revision: "r2" })],
      put: [json(form({ revision: "r2" })), json(form({ revision: "r3" }))],
    });
    let dialog = await edit();
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    await waitFor(() => { expect(screen.queryByRole("dialog")).toBeNull(); });
    dialog = await edit();
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    await waitFor(() => { expect(puts()).toHaveLength(2); });
    expect(puts().map((call) => (call.body as { revision: string }).revision)).toEqual(["r1", "r2"]);
  });

  it("«Зберегти» надсилає новий ліміт і профіль телевізора, кабінет показує нове", async () => {
    const saved = { ...SAVED, download_limit_gb: 120, tv_dolby_vision: false, tv_max_mbps: 80 };
    const { puts } = setup({ put: [json(form({ revision: "r2", settings: saved }))] });
    const dialog = await edit();
    type(LIMIT, "120");
    await userEvent.click(dialog.getByRole("checkbox", { name: TV_DV }));
    type(TV_MBPS, "80");
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    await waitFor(() => { expect(screen.queryByRole("dialog")).toBeNull(); });
    expect(puts()[0]?.body).toMatchObject({ download_limit_gb: 120, tv_dolby_vision: false, tv_max_mbps: 80 });
    expect(fact("Місце під скачування")).toHaveTextContent("120 ГБ");
    expect(fact("Телевізор")).toHaveTextContent("Dolby Vision немає · до 80 Мбіт/с");
  });

  it.each(["0", "-5", "2.5", "багато", ""])("ліміт «%s» → пояснення біля поля, на сервер нічого не йде", async (value) => {
    const { puts } = setup();
    const dialog = await edit();
    type(LIMIT, value);
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    expect(dialog.getByLabelText(LIMIT)).toHaveAccessibleDescription("Вкажіть ціле число гігабайт більше нуля.");
    expect(puts()).toHaveLength(0);
    expect(screen.getByRole("dialog")).toBeVisible();
  });

  it.each(["0", "-1", "0.5", "швидко", ""])("бітрейт «%s» → пояснення біля поля, на сервер нічого не йде", async (value) => {
    const { puts } = setup();
    const dialog = await edit();
    type(TV_MBPS, value);
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    expect(dialog.getByLabelText(TV_MBPS)).toHaveAccessibleDescription("Вкажіть ціле число Мбіт/с більше нуля.");
    expect(dialog.getByLabelText(LIMIT)).not.toHaveAttribute("aria-invalid");
    expect(puts()).toHaveLength(0);
  });

  it("сервер відмовив щодо ліміту (422) → його текст біля поля ліміту", async () => {
    const message = "Ліміт — ціле число гігабайт більше нуля";
    const refusal = json({ code: "invalid_value", message, field_errors: [{ field: "download_limit_gb", message }], correlation_id: "x" }, 422);
    setup({ put: [refusal] });
    const dialog = await edit();
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    expect(await dialog.findByLabelText(LIMIT)).toHaveAccessibleDescription(message);
  });

  it("«Скасувати» повертає ліміт і профіль телевізора, нічого не надсилає", async () => {
    const { puts } = setup();
    let dialog = await edit();
    type(LIMIT, "120");
    await userEvent.click(dialog.getByRole("checkbox", { name: TV_DV }));
    await userEvent.click(dialog.getByRole("button", { name: "Скасувати" }));
    expect(puts()).toHaveLength(0);
    expect(fact("Місце під скачування")).toHaveTextContent("70 ГБ");
    dialog = await edit();
    expect(dialog.getByLabelText(LIMIT)).toHaveValue("70");
    expect(dialog.getByRole("checkbox", { name: TV_DV })).toBeChecked();
  });

  it("«Скасувати» → нічого не надіслано, кабінет без змін", async () => {
    const { puts } = setup();
    const dialog = await edit();
    await userEvent.click(dialog.getByRole("checkbox", { name: "Toloka" }));
    type(WAIT[0] ?? "", "07:30");
    await userEvent.click(dialog.getByRole("button", { name: "Скасувати" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(puts()).toHaveLength(0);
    expect(fact("Вимкнені трекери")).toHaveTextContent("Rutracker");
    expect(fact("Лист очікування")).toHaveTextContent("Щодня о 09:00 і 18:00");
  });

  it("повторне відкриття після «Скасувати» не пам'ятає незбережених правок", async () => {
    setup();
    let dialog = await edit();
    type(WAIT[0] ?? "", "07:30");
    await userEvent.click(dialog.getByRole("button", { name: "Скасувати" }));
    dialog = await edit();
    expect(dialog.getByLabelText(WAIT[0] ?? "")).toHaveValue("09:00");
  });

  it("усі трекери вимкнено → пояснення біля поля, на сервер нічого не йде", async () => {
    const { puts } = setup();
    const dialog = await edit();
    await userEvent.click(dialog.getByRole("checkbox", { name: "Toloka" }));
    await userEvent.click(dialog.getByRole("checkbox", { name: "Кінохвиля" }));
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    expect(dialog.getByRole("group", { name: "Трекери для пошуку" })).toHaveAccessibleDescription("Виберіть хоча б один трекер.");
    expect(puts()).toHaveLength(0);
    expect(screen.getByRole("dialog")).toBeVisible();
  });

  it("два однакові часи листа → пояснення біля поля, на сервер нічого не йде", async () => {
    const { puts } = setup();
    const dialog = await edit();
    type(WAIT[1] ?? "", "09:00");
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    expect(dialog.getByLabelText(WAIT[1] ?? "")).toHaveAccessibleDescription("Вкажіть два різні часи перевірки листа.");
    expect(dialog.getByLabelText(SERIES[1] ?? "")).not.toHaveAttribute("aria-invalid");
    expect(puts()).toHaveLength(0);
  });

  it("два однакові часи серій → пояснення біля поля, на сервер нічого не йде", async () => {
    const { puts } = setup();
    const dialog = await edit();
    type(SERIES[1] ?? "", "08:00");
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    expect(dialog.getByLabelText(SERIES[1] ?? "")).toHaveAccessibleDescription("Вкажіть два різні часи перевірки серій.");
    expect(puts()).toHaveLength(0);
  });

  it("порожній час → пояснення біля поля", async () => {
    const { puts } = setup();
    const dialog = await edit();
    type(WAIT[0] ?? "", "");
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    expect(dialog.getByLabelText(WAIT[0] ?? "")).toHaveAccessibleDescription("Вкажіть час перевірки листа.");
    expect(puts()).toHaveLength(0);
  });

  it("сервер відмовив біля поля (422) → його текст біля цього поля, вікно лишається", async () => {
    const refusal = json({ code: "invalid_value", message: "Невідома часова зона: Mars", field_errors: [{ field: "timezone", message: "Невідома часова зона: Mars" }], correlation_id: "x" }, 422);
    setup({ put: [refusal] });
    const dialog = await edit();
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    expect(await dialog.findByRole("combobox", { name: "Часовий пояс" })).toHaveAccessibleDescription("Невідома часова зона: Mars");
    expect(screen.getByRole("dialog")).toBeVisible();
  });

  it("ремукс вимкнено → перетворення Dolby Vision недоступне й не надсилається", async () => {
    const { puts } = setup({ reads: [form({ settings: { ...SAVED, remux_dv: true } })], put: [json(form({ settings: { ...SAVED, remux: false } }))] });
    const dialog = await edit();
    const dv = dialog.getByRole("checkbox", { name: "Перетворювати Dolby Vision P7 на P8.1" });
    expect(dv).toBeEnabled();
    await userEvent.click(dialog.getByRole("checkbox", { name: "Автоматичний ремукс після скачування" }));
    expect(dv).toBeDisabled();
    expect(dv).not.toBeChecked();
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    await waitFor(() => { expect(puts()).toHaveLength(1); });
    expect(puts()[0]?.body).toMatchObject({ remux: false, remux_dv: false });
  });

  it("ремукс уже вимкнено → перетворення Dolby Vision недоступне з початку", async () => {
    setup({ reads: [form({ settings: { ...SAVED, remux: false } })] });
    const dialog = await edit();
    expect(dialog.getByRole("checkbox", { name: "Перетворювати Dolby Vision P7 на P8.1" })).toBeDisabled();
  });

  it("двоє правлять одночасно → другий бачить, що значення змінились, і нові значення", async () => {
    const changed = { ...SAVED, timezone: "UTC", wait_times: ["10:00", "20:00"] };
    const conflict = json({ code: "settings_changed", message: "Налаштування вже змінили", field_errors: [], correlation_id: "x" }, 409);
    const { puts } = setup({ reads: [form(), form({ revision: "r2", settings: changed })], put: [conflict] });
    const dialog = await edit();
    type(SERIES[0] ?? "", "07:00");
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    expect((await screen.findAllByRole("alert")).map((alert) => alert.textContent)).toContain("Налаштування вже змінили. Нижче нові значення: перевірте їх і збережіть ще раз.");
    expect(dialog.getByRole("combobox", { name: "Часовий пояс" })).toHaveValue("UTC");
    expect(dialog.getByLabelText(WAIT[0] ?? "")).toHaveValue("10:00");
    expect(dialog.getByLabelText(SERIES[0] ?? "")).toHaveValue("08:00");
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    await waitFor(() => { expect(puts()).toHaveLength(2); });
    expect((puts()[1]?.body as { revision: string }).revision).toBe("r2");
  });

  it("Prowlarr не відповідає → перелік трекерів невідомий, решту можна зберегти без трекерів", async () => {
    const { puts } = setup({ reads: [form({ trackers: null })], put: [json(form({ trackers: null }))] });
    const dialog = await edit();
    expect(dialog.getByText("Перелік трекерів зараз недоступний: Prowlarr не відповідає.")).toBeVisible();
    expect(dialog.queryByRole("checkbox", { name: "Rutracker" })).toBeNull();
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    await waitFor(() => { expect(puts()).toHaveLength(1); });
    expect(puts()[0]?.body).not.toHaveProperty("disabled_trackers");
  });

  it("форму не вдалося прочитати → повідомлення, а не порожня форма", async () => {
    setup({ reads: [json({ code: "internal_error" }, 500)] });
    await userEvent.click(await screen.findByRole("button", { name: "Редагувати" }));
    expect(await screen.findByText("Не вдалося завантажити налаштування")).toBeVisible();
    expect(screen.queryByRole("checkbox", { name: "Toloka" })).toBeNull();
  });

  it("збереження не вдалося через мережу → повідомлення, вікно й правки лишаються", async () => {
    setup({ put: [json({ code: "internal_error" }, 500)] });
    const dialog = await edit();
    type(WAIT[0] ?? "", "07:30");
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    expect(await dialog.findByText("Не вдалося зберегти. Спробуйте ще раз.")).toBeVisible();
    expect(dialog.getByLabelText(WAIT[0] ?? "")).toHaveValue("07:30");
  });

  it("мови, найнижча якість і екранки — з чинними значеннями, мови в збереженому порядку", async () => {
    setup({ reads: [form({ settings: { ...SAVED, languages: ["en", "uk", "ru"], min_quality: "720p", screeners: true } })] });
    const dialog = await edit();
    expect(shownLanguages()).toEqual([
      expect.stringContaining("Англійська"),
      expect.stringContaining("Українська"),
      expect.stringContaining("Російська"),
    ]);
    expect(dialog.getByRole("combobox", { name: QUALITY })).toHaveValue("720p");
    expect(dialog.getByRole("checkbox", { name: SCREENERS })).toBeChecked();
  });

  it("якість можна вибрати лише з 4K, 1080p і 720p", async () => {
    setup();
    const dialog = await edit();
    const options = within(dialog.getByRole("combobox", { name: QUALITY })).getAllByRole("option").map((option) => option.textContent);
    expect(options).toEqual(["4K", "1080p", "720p"]);
  });

  it("мову додають: вона стає в кінець списку й іде в запиті", async () => {
    const { puts } = setup();
    const dialog = await edit();
    await userEvent.selectOptions(dialog.getByRole("combobox", { name: NEW_LANG }), "Англійська");
    await userEvent.click(dialog.getByRole("button", { name: "Додати мову" }));
    expect(shownLanguages()).toHaveLength(3);
    expect(shownLanguages()[2]).toContain("Англійська");
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    await waitFor(() => { expect(puts()).toHaveLength(1); });
    expect(puts()[0]?.body).toMatchObject({ languages: ["uk", "ru", "en"] });
  });

  it("мова, що вже в списку, не пропонується для додавання вдруге", async () => {
    setup();
    const dialog = await edit();
    const options = within(dialog.getByRole("combobox", { name: NEW_LANG })).getAllByRole("option").map((option) => option.textContent);
    expect(options).not.toContain("Українська");
    expect(options).not.toContain("Російська");
    expect(options).toContain("Англійська");
  });

  it("мову прибирають: решта лишається в порядку", async () => {
    const { puts } = setup({ reads: [form({ settings: { ...SAVED, languages: ["uk", "ru", "en"] } })] });
    const dialog = await edit();
    await userEvent.click(dialog.getByRole("button", { name: "Прибрати Російська" }));
    expect(shownLanguages()).toHaveLength(2);
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    await waitFor(() => { expect(puts()).toHaveLength(1); });
    expect(puts()[0]?.body).toMatchObject({ languages: ["uk", "en"] });
  });

  it("мову переставляють нижче й вище", async () => {
    const { puts } = setup({ reads: [form({ settings: { ...SAVED, languages: ["uk", "ru", "en"] } })] });
    const dialog = await edit();
    await userEvent.click(dialog.getByRole("button", { name: "Нижче Українська" }));
    expect(shownLanguages()[0]).toContain("Російська");
    await userEvent.click(dialog.getByRole("button", { name: "Вище Англійська" }));
    expect(shownLanguages().map((line) => line.slice(0, 5))).toEqual(["Росій", "Англі", "Украї"]);
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    await waitFor(() => { expect(puts()).toHaveLength(1); });
    expect(puts()[0]?.body).toMatchObject({ languages: ["ru", "en", "uk"] });
  });

  it("перша мова не йде вище, остання — нижче", async () => {
    setup();
    const dialog = await edit();
    expect(dialog.getByRole("button", { name: "Вище Українська" })).toBeDisabled();
    expect(dialog.getByRole("button", { name: "Нижче Російська" })).toBeDisabled();
  });

  it("мова, якої нема в короткому переліку, показується кодом і зберігається", async () => {
    const { puts } = setup({ reads: [form({ settings: { ...SAVED, languages: ["uk", "nl"] } })] });
    const dialog = await edit();
    expect(shownLanguages()[1]).toContain("nl");
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    await waitFor(() => { expect(puts()).toHaveLength(1); });
    expect(puts()[0]?.body).toMatchObject({ languages: ["uk", "nl"] });
  });

  it("усі мови прибрано → пояснення біля списку, на сервер нічого не йде", async () => {
    const { puts } = setup();
    const dialog = await edit();
    await userEvent.click(dialog.getByRole("button", { name: "Прибрати Українська" }));
    await userEvent.click(dialog.getByRole("button", { name: "Прибрати Російська" }));
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    expect(screen.getByRole("list", { name: LANGS })).toHaveAccessibleDescription("Залишіть хоча б одну мову.");
    expect(puts()).toHaveLength(0);
    expect(screen.getByRole("dialog")).toBeVisible();
  });

  it("«Зберегти» надсилає якість і екранки, кабінет показує мови, якість і екранки", async () => {
    const saved = { ...SAVED, languages: ["en", "uk"], min_quality: "4K", screeners: true };
    const { puts } = setup({ put: [json(form({ revision: "r2", settings: saved }))] });
    const dialog = await edit();
    await userEvent.selectOptions(dialog.getByRole("combobox", { name: QUALITY }), "4K");
    await userEvent.click(dialog.getByRole("checkbox", { name: SCREENERS }));
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    await waitFor(() => { expect(screen.queryByRole("dialog")).toBeNull(); });
    expect(puts()[0]?.body).toMatchObject({ min_quality: "4K", screeners: true });
    expect(fact(LANGS)).toHaveTextContent("Англійська, Українська");
    expect(fact(QUALITY)).toHaveTextContent("4K");
    expect(fact("Екранки")).toHaveTextContent("Шукати");
  });

  it("кабінет показує мови, якість і екранки до редагування", async () => {
    setup();
    await screen.findByRole("button", { name: "Редагувати" });
    expect(fact(LANGS)).toHaveTextContent("Українська, Російська");
    expect(fact(QUALITY)).toHaveTextContent("1080p");
    expect(fact("Екранки")).toHaveTextContent("Не шукати");
  });

  it("сервер відмовив щодо мов (422) → його текст біля списку мов", async () => {
    const message = "Невідомий код мови «xx»";
    const refusal = json({ code: "invalid_value", message, field_errors: [{ field: "languages", message }], correlation_id: "x" }, 422);
    setup({ put: [refusal] });
    const dialog = await edit();
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    await waitFor(() => { expect(screen.getByRole("list", { name: LANGS })).toHaveAccessibleDescription(message); });
  });

  it("сервер відмовив щодо якості (422) → його текст біля поля якості", async () => {
    const message = "Найнижча якість — 4K, 1080p або 720p";
    const refusal = json({ code: "invalid_value", message, field_errors: [{ field: "min_quality", message }], correlation_id: "x" }, 422);
    setup({ put: [refusal] });
    const dialog = await edit();
    await userEvent.click(dialog.getByRole("button", { name: "Зберегти" }));
    expect(await dialog.findByRole("combobox", { name: QUALITY })).toHaveAccessibleDescription(message);
  });

  it("«Скасувати» повертає мови, якість і екранки, нічого не надсилає", async () => {
    const { puts } = setup();
    let dialog = await edit();
    await userEvent.click(dialog.getByRole("button", { name: "Прибрати Російська" }));
    await userEvent.selectOptions(dialog.getByRole("combobox", { name: QUALITY }), "720p");
    await userEvent.click(dialog.getByRole("checkbox", { name: SCREENERS }));
    await userEvent.click(dialog.getByRole("button", { name: "Скасувати" }));
    expect(puts()).toHaveLength(0);
    expect(fact(LANGS)).toHaveTextContent("Українська, Російська");
    expect(fact(QUALITY)).toHaveTextContent("1080p");
    dialog = await edit();
    expect(shownLanguages()).toHaveLength(2);
    expect(dialog.getByRole("combobox", { name: QUALITY })).toHaveValue("1080p");
    expect(dialog.getByRole("checkbox", { name: SCREENERS })).not.toBeChecked();
  });
});
