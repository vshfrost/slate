import { render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { routes } from "../src/routes";

const GB = 1024 ** 3;

const json = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const account = (extra: Record<string, unknown> = {}) => ({
  version: "1.4.2",
  services: [
    { id: "jellyfin", name: "Jellyfin", description: "Дивитися фільми та серіали, вибирати озвучення й субтитри.", url: "http://192.168.1.20:8096" },
    { id: "torrserver", name: "TorrServer", description: "Перевіряти активні стріми й підготовку відео до перегляду.", url: "http://192.168.1.20:8090" },
  ],
  disk: { used_bytes: 20 * GB, limit_bytes: 70 * GB, free_bytes: 500 * GB, available_bytes: 50 * GB },
  telegram: { connected: true, group: "Кіно на двох", bot: { name: "Кадрик", username: "kadr_bot" }, command: null },
  settings: {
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
  },
  prowlarr: { available: true, command: null },
  qbittorrent: { available: true, command: null },
  problems: [],
  ...extra,
});

// Мережа — межа: підміняється лише fetch.
function open(body: object) {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => (body instanceof Error ? Promise.reject(body) : Promise.resolve(json(body)))),
  );
  render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/account"] })} />);
}

const page = async () => within(await screen.findByRole("main"));
// Підпис і значення поруч: `<dt>Підпис</dt><dd>значення</dd>`.
const fact = (label: string) => screen.getByText(label, { selector: "dt" }).nextElementSibling;

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("кабінет", () => {
  it("показує версію slate", async () => {
    open(account());
    expect(await screen.findByText("slate 1.4.2")).toBeVisible();
  });

  it("Jellyfin і TorrServer — посилання з описом, що відкриваються в новій вкладці", async () => {
    open(account());
    const main = await page();
    const jellyfin = await main.findByRole("link", { name: "Jellyfin · відкрити в новій вкладці" });
    expect(jellyfin).toHaveAttribute("href", "http://192.168.1.20:8096");
    expect(jellyfin).toHaveAttribute("target", "_blank");
    expect(jellyfin.getAttribute("rel")).toContain("noopener");
    expect(within(jellyfin).getByText("Дивитися фільми та серіали, вибирати озвучення й субтитри.")).toBeVisible();
    const torrserver = main.getByRole("link", { name: "TorrServer · відкрити в новій вкладці" });
    expect(torrserver).toHaveAttribute("href", "http://192.168.1.20:8090");
    expect(torrserver).toHaveAttribute("target", "_blank");
  });

  it("адреси борди нема: у кабінеті лише два посилання", async () => {
    open(account());
    const main = await page();
    await main.findByRole("link", { name: /Jellyfin/ });
    expect(main.getAllByRole("link")).toHaveLength(2);
  });

  it("місце: зайнято, межа, скільки ще можна скачати і смуга", async () => {
    open(account());
    const main = await page();
    expect(await main.findByText("Зайнято 20 ГБ з 70 ГБ")).toBeVisible();
    expect(main.getByText("Можна скачати ще 50 ГБ")).toBeVisible();
    expect(main.getByRole("progressbar", { name: "Місце, зайняте slate" })).toHaveAttribute("aria-valuenow", "29");
  });

  it("місце: дробові гігабайти пишуться з комою", async () => {
    open(account({ disk: { used_bytes: 12.5 * GB, limit_bytes: 70 * GB, free_bytes: null, available_bytes: 57.5 * GB } }));
    const main = await page();
    expect(await main.findByText("Зайнято 12,5 ГБ з 70 ГБ")).toBeVisible();
    expect(main.getByText("Можна скачати ще 57,5 ГБ")).toBeVisible();
  });

  it("Telegram підключено → назва групи й бота", async () => {
    open(account());
    await page();
    expect(await screen.findByText("Підключено")).toBeVisible();
    expect(fact("Група")).toHaveTextContent("Кіно на двох");
    expect(fact("Бот")).toHaveTextContent("Кадрик · @kadr_bot");
  });

  it("Telegram не підключено → команда slate setup telegram", async () => {
    open(account({ telegram: { connected: false, group: null, bot: null, command: "slate setup telegram" } }));
    const main = await page();
    expect(await main.findByText("slate setup telegram")).toBeVisible();
    expect(main.queryByText("Група", { selector: "dt" })).not.toBeInTheDocument();
  });

  it("налаштування: трекери, час листа й серій, часовий пояс, ремукс, Dolby Vision", async () => {
    open(account());
    await page();
    await screen.findByText("slate 1.4.2");
    expect(fact("Вимкнені трекери")).toHaveTextContent("Rutracker");
    expect(fact("Лист очікування")).toHaveTextContent("Щодня о 09:00 і 18:00");
    expect(fact("Нові серії")).toHaveTextContent("Щодня о 08:00 і 21:15");
    expect(fact("Часовий пояс")).toHaveTextContent("Europe/Warsaw");
    expect(fact("Ремукс")).toHaveTextContent("Автоматично після скачування");
    expect(fact("Dolby Vision")).toHaveTextContent("Перетворення P7 → P8.1 вимкнено");
  });

  it("налаштування: усі трекери ввімкнені, ремукс і Dolby Vision увімкнені", async () => {
    open(account({ settings: { ...account().settings, disabled_trackers: [], remux: true, remux_dv: true } }));
    await page();
    await screen.findByText("slate 1.4.2");
    expect(fact("Вимкнені трекери")).toHaveTextContent("немає");
    expect(fact("Dolby Vision")).toHaveTextContent("Перетворення P7 → P8.1 увімкнено");
  });

  it("ремукс вимкнено → так і написано", async () => {
    open(account({ settings: { ...account().settings, remux: false } }));
    await page();
    await screen.findByText("slate 1.4.2");
    expect(fact("Ремукс")).toHaveTextContent("Вимкнено");
  });

  it("налаштування змінює лише «Редагувати»: полів у кабінеті нема, поки форму не відкрито", async () => {
    open(account());
    const main = await page();
    await main.findByText("slate 1.4.2");
    expect(main.getAllByRole("button").map((button) => button.getAttribute("aria-label") ?? button.textContent)).toEqual([
      "Prowlarr · відкрити в новій вкладці",
      "qBittorrent · відкрити в новій вкладці",
      "Редагувати",
    ]);
    for (const role of ["textbox", "checkbox", "combobox", "switch"]) {
      expect(main.queryAllByRole(role)).toHaveLength(0);
    }
  });

  it("сервіс не відповідає → кабінет відкрито, збій названо, місце «невідоме»", async () => {
    open(account({ disk: null, problems: [{ service: "qBittorrent", text: "qBittorrent не відповідає: місце невідоме" }] }));
    const main = await page();
    expect(await main.findByRole("alert")).toHaveTextContent("qBittorrent не відповідає");
    expect(main.getByText("Місце невідоме")).toBeVisible();
    expect(main.getByRole("link", { name: /Jellyfin/ })).toBeVisible();
    expect(main.queryByRole("progressbar")).not.toBeInTheDocument();
  });

  it("Telegram підключено, але не відповідає → «невідомо» замість назв і збій названо", async () => {
    open(account({
      telegram: { connected: true, group: null, bot: null, command: null },
      problems: [{ service: "Telegram", text: "Telegram не відповідає: назв групи й бота нема" }],
    }));
    const main = await page();
    expect(await main.findByRole("alert")).toHaveTextContent("Telegram не відповідає");
    expect(fact("Група")).toHaveTextContent("невідомо");
    expect(fact("Бот")).toHaveTextContent("невідомо");
  });

  it("slate не відповідає → помилка з «Повторити», меню на місці", async () => {
    open(new TypeError("Failed to fetch"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Не вдалося завантажити");
    expect(screen.getByRole("button", { name: "Повторити" })).toBeVisible();
  });
});
