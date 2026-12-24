import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { routes } from "../src/routes";

const URL_OF_PROWLARR = "http://192.168.1.20:8092/";
const SECOND = 1000;

const json = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const account = (prowlarr: unknown = { available: true, command: null }) => ({
  version: "1.4.2",
  services: [
    { id: "jellyfin", name: "Jellyfin", description: "Дивитися фільми.", url: "http://192.168.1.20:8096" },
    { id: "torrserver", name: "TorrServer", description: "Перевіряти стріми.", url: "http://192.168.1.20:8090" },
  ],
  prowlarr,
  qbittorrent: { available: true, command: null },
  disk: null,
  telegram: { connected: false, group: null, bot: null, command: "slate setup telegram" },
  settings: { disabled_trackers: [], wait_times: ["09:00"], series_times: ["08:00"], timezone: "Europe/Kyiv", remux: true, remux_dv: false, download_limit_gb: 70, tv_dolby_vision: true, tv_max_mbps: 150, languages: ["uk", "ru"], min_quality: "1080p", screeners: false },
  problems: [],
});

type Tab = { closed: boolean; location: { href: string }; close: ReturnType<typeof vi.fn>; focus: ReturnType<typeof vi.fn> };
type Access = { post: Response; put: () => Response };

// Мережа й вікна — межа: підміняються fetch і window.open; решта — справжня борда.
function setup(prowlarr: unknown = { available: true, command: null }, access: Partial<Access> = {}) {
  const calls: { method: string; url: string }[] = [];
  const tab: Tab = { closed: false, location: { href: "" }, close: vi.fn(), focus: vi.fn() };
  const open = vi.fn((): Tab | null => tab);
  vi.stubGlobal("open", open);
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push({ method, url: input });
      if (input === "/board/account") return Promise.resolve(json(account(prowlarr)));
      if (input === "/board/prowlarr/access") {
        if (method === "POST") return Promise.resolve(access.post ?? json({ url: URL_OF_PROWLARR }));
        if (method === "PUT") return Promise.resolve(access.put?.() ?? new Response(null, { status: 204 }));
        return Promise.resolve(new Response(null, { status: 204 }));
      }
      return Promise.resolve(json({ items: [], total: 0, unavailable: [] }));
    }),
  );
  const router = createMemoryRouter(routes, { initialEntries: ["/account"] });
  render(<RouterProvider router={router} />);
  const sent = (method: string) => calls.filter((call) => call.method === method && call.url === "/board/prowlarr/access");
  return { tab, open, calls, router, sent };
}

const card = async () => within(await screen.findByRole("main")).findByRole("button", { name: "Prowlarr · відкрити в новій вкладці" });
const press = async () => {
  fireEvent.click(await card());
  await act(() => vi.advanceTimersByTimeAsync(0));
};
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("Prowlarr у кабінеті", () => {
  it("картка Prowlarr — кнопка з описом, не посилання з адресою", async () => {
    setup();
    const button = await card();
    expect(within(button).getByText("Prowlarr")).toBeVisible();
    expect(within(button).getByText("Додавати, змінювати, перевіряти й видаляти трекери та налаштування пошуку.")).toBeVisible();
    expect(button).not.toHaveAttribute("href");
    expect(within(screen.getByRole("main")).queryByRole("link", { name: /Prowlarr/ })).not.toBeInTheDocument();
  });

  it("без натискання нічого не питає в Prowlarr і не відкриває вкладок", async () => {
    const { open, sent } = setup();
    await card();
    await pass(30 * SECOND);
    expect(open).not.toHaveBeenCalled();
    expect(sent("POST")).toHaveLength(0);
    expect(sent("PUT")).toHaveLength(0);
  });

  it("натискання відкриває нову вкладку одразу, просить доступ і спрямовує вкладку на адресу Prowlarr", async () => {
    const { open, tab, sent } = setup();
    fireEvent.click(await card());
    // Вкладку відкрито в самому обробнику натискання: інакше браузер вважатиме її спливним вікном.
    expect(open).toHaveBeenCalledWith("", "_blank");
    await act(() => vi.advanceTimersByTimeAsync(0));
    expect(sent("POST")).toHaveLength(1);
    expect(tab.location.href).toBe(URL_OF_PROWLARR);
  });

  it("адреса Prowlarr не містить ключа API чи пароля", async () => {
    const { tab } = setup();
    await press();
    expect(new URL(tab.location.href).search).toBe("");
    expect(tab.location.href).not.toMatch(/key|pass|token/i);
  });

  it("поки вкладка відкрита, борда регулярно подає сигнал: не рідше разу на хвилину", async () => {
    const { sent } = setup();
    await press();
    await pass(15 * SECOND);
    expect(sent("PUT").length).toBeGreaterThanOrEqual(1);
    const before = sent("PUT").length;
    await pass(5 * 60 * SECOND);
    expect(sent("PUT").length - before).toBeGreaterThanOrEqual(5);
  });

  it("вкладку закрито → доступ закривається протягом 10 с і сигнали припиняються", async () => {
    const { tab, sent } = setup();
    await press();
    await pass(30 * SECOND);
    tab.closed = true;
    await pass(10 * SECOND);
    expect(sent("DELETE")).toHaveLength(1);
    const puts = sent("PUT").length;
    await pass(2 * 60 * SECOND);
    expect(sent("PUT")).toHaveLength(puts);
    expect(sent("DELETE")).toHaveLength(1);
  });

  it("кабінет закрито, борда відкрита, вкладка Prowlarr відкрита → сигнали тривають", async () => {
    const { router, sent } = setup();
    await press();
    await act(() => router.navigate("/"));
    await pass(15 * SECOND);
    const before = sent("PUT").length;
    await pass(3 * 60 * SECOND);
    expect(router.state.location.pathname).toBe("/");
    expect(sent("PUT").length - before).toBeGreaterThanOrEqual(3);
    expect(sent("DELETE")).toHaveLength(0);
  });

  it("повторне натискання, поки вкладка відкрита, повертає до неї і не просить новий доступ", async () => {
    const { open, tab, sent } = setup();
    await press();
    await press();
    expect(open).toHaveBeenCalledTimes(1);
    expect(tab.focus).toHaveBeenCalled();
    expect(sent("POST")).toHaveLength(1);
  });

  it("після закриття вкладки натискання відкриває нову і просить новий доступ", async () => {
    const { open, tab, sent } = setup();
    await press();
    tab.closed = true;
    await pass(10 * SECOND);
    tab.closed = false;
    await press();
    expect(open).toHaveBeenCalledTimes(2);
    expect(sent("POST")).toHaveLength(2);
  });

  it("Prowlarr не працює → текст від slate, порожня вкладка закривається, сигналів нема", async () => {
    const message = "Prowlarr не відповідає. Перевірте службу: systemctl status prowlarr";
    const { tab, sent } = setup(undefined, {
      post: json({ code: "prowlarr_unavailable", message, field_errors: [], correlation_id: "x" }, 502),
    });
    await press();
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(tab.close).toHaveBeenCalled();
    expect(tab.location.href).toBe("");
    await pass(60 * SECOND);
    expect(sent("PUT")).toHaveLength(0);
  });

  it("slate не відповів → зрозумілий текст замість мовчання", async () => {
    const { tab } = setup(undefined, { post: json({}, 500) });
    await press();
    expect(await screen.findByRole("alert")).toHaveTextContent("Не вдалося відкрити Prowlarr. Спробуйте ще раз.");
    expect(tab.close).toHaveBeenCalled();
  });

  it("браузер не дав відкрити вкладку → про це сказано, доступ не просять", async () => {
    const { open, sent } = setup();
    open.mockReturnValue(null);
    await press();
    expect(await screen.findByRole("alert")).toHaveTextContent("Браузер не дав відкрити нову вкладку. Дозвольте її для цієї адреси й спробуйте ще раз.");
    expect(sent("POST")).toHaveLength(0);
  });

  it("доступ закрито на сервері (сигнал → 404) → сигнали припиняються, людина знає, що робити", async () => {
    const { sent } = setup(undefined, { put: () => json({}, 404) });
    await press();
    await pass(15 * SECOND);
    expect(await screen.findByRole("alert")).toHaveTextContent("Доступ до Prowlarr закрито. Натисніть ще раз.");
    const puts = sent("PUT").length;
    await pass(60 * SECOND);
    expect(sent("PUT")).toHaveLength(puts);
  });

  it("slate не може увійти в Prowlarr сам → кнопки нема, є команда slate prowlarr", async () => {
    const { open } = setup({ available: false, command: "slate prowlarr" });
    const main = within(await screen.findByRole("main"));
    expect(await main.findByText("slate prowlarr")).toBeVisible();
    expect(main.queryByRole("button", { name: /Prowlarr/ })).not.toBeInTheDocument();
    expect(open).not.toHaveBeenCalled();
  });
});
