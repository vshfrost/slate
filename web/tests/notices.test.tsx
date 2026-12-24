import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { routes } from "../src/routes";
import { json } from "./support/title";

const POLL = 5000;

type Link = { kind: "title" | "search" | "wait"; id: string } | null;
type Item = { id: string; kind: string; title: string; text: string; at: string; unread: boolean; link: Link };
const item = (patch: Partial<Item> = {}): Item => ({
  id: "n1",
  kind: "downloaded",
  title: "⬇️ готово в Jellyfin",
  text: "Dune",
  at: "2026-01-02T10:00:00Z",
  unread: true,
  link: { kind: "title", id: "t1" },
  ...patch,
});

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

type Call = { method: string; path: string };
const calls: Call[] = [];

// Сервер сповіщень у пам'яті: читання, «прочитано» й «прибрати» міняють його стан, як справжній.
function server(initial: Item[], options: { down?: boolean } = {}) {
  const state = { items: initial };
  calls.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string | URL | Request, init?: RequestInit) => {
      const raw = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const url = new URL(raw, "http://slate.test");
      const method = init?.method ?? "GET";
      if (url.pathname.startsWith("/board/notifications")) {
        if (options.down) return Promise.resolve(new Response(null, { status: 500 }));
        if (method !== "GET") calls.push({ method, path: url.pathname });
        if (method === "POST" && url.pathname === "/board/notifications/read") {
          state.items = state.items.map((i) => ({ ...i, unread: false }));
          return Promise.resolve(new Response(null, { status: 204 }));
        }
        if (method === "DELETE") {
          state.items = state.items.filter((i) => url.pathname !== `/board/notifications/${i.id}`);
          return Promise.resolve(new Response(null, { status: 204 }));
        }
        return Promise.resolve(json({ unread: state.items.filter((i) => i.unread).length, items: state.items }));
      }
      return Promise.resolve(new Response(null, { status: 404 }));
    }),
  );
  return state;
}

function open(path = "/") {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}

const later = async (ms = POLL) => {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
};

const bell = (name = "Сповіщення") => screen.findByRole("button", { name });

describe("дзвіночок: лічильник", () => {
  it("є непрочитані — на дзвіночку їх кількість", async () => {
    server([item(), item({ id: "n2" })]);
    open();
    expect(await bell("Сповіщення, нових: 2")).toBeVisible();
  });

  it("нове з'являється саме, без перезавантаження", async () => {
    const state = server([item()]);
    open();
    await bell("Сповіщення, нових: 1");
    state.items = [item({ id: "n2", kind: "remux", title: "✅ ремукс готовий", link: null }), ...state.items];
    await later();
    expect(await bell("Сповіщення, нових: 2")).toBeVisible();
  });
});

describe("дзвіночок: вікно", () => {
  it("без сповіщень — «Сповіщень поки нема»", async () => {
    server([]);
    open();
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(await bell());
    expect(within(await screen.findByRole("dialog", { name: "Сповіщення" })).getByText("Сповіщень поки нема")).toBeVisible();
  });

  it("кожне сповіщення має вид, заголовок і текст", async () => {
    server([
      item(),
      item({ id: "n2", kind: "search_ready", title: "🔎 дюна", text: "Знайшлося 12 роздач", link: { kind: "search", id: "s1" } }),
    ]);
    open();
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(await bell("Сповіщення, нових: 2"));
    const dialog = await screen.findByRole("dialog", { name: "Сповіщення" });
    expect(within(dialog).getByRole("button", { name: /Скачано.*готово в Jellyfin.*Dune/ })).toBeVisible();
    expect(within(dialog).getByRole("button", { name: /Пошук готовий.*дюна.*Знайшлося 12 роздач/ })).toBeVisible();
  });

  it("відкрив — усе прочитано: лічильник зник, але нові у вікні ще позначені", async () => {
    server([item(), item({ id: "n2", unread: false, title: "Старе" })]);
    open();
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(await bell("Сповіщення, нових: 1"));
    const dialog = await screen.findByRole("dialog", { name: "Сповіщення" });
    await waitFor(() => { expect(calls.filter((c) => c.path === "/board/notifications/read")).toHaveLength(1); });
    expect(within(dialog).getAllByText("Нове")).toHaveLength(1);
    expect(await bell()).not.toHaveTextContent(/\d/);
  });

  it("після перезавантаження прочитане лишається прочитаним", async () => {
    server([item()]);
    const first = open();
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(await bell("Сповіщення, нових: 1"));
    await waitFor(() => { expect(calls).toHaveLength(1); });
    first.dispose();
    document.body.innerHTML = "";
    open();
    expect(await bell()).not.toHaveTextContent(/\d/);
  });

  it("друге відкриття — вже без позначки «Нове»", async () => {
    server([item()]);
    open();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await user.click(await bell("Сповіщення, нових: 1"));
    await user.click(await screen.findByRole("button", { name: "Закрити" }));
    await later();
    await user.click(await bell());
    expect(within(await screen.findByRole("dialog", { name: "Сповіщення" })).queryByText("Нове")).not.toBeInTheDocument();
  });
});

describe("дзвіночок: куди веде сповіщення", () => {
  const cases: [string, Item, string][] = [
    ["тайтл", item(), "/title/t1"],
    ["пошук", item({ kind: "add_failed", title: "Роздача 1", link: { kind: "search", id: "s1" } }), "/search/s1"],
    ["лист", item({ kind: "found", title: "🎬 Dune: зʼявилась роздача", link: { kind: "wait", id: "" } }), "/wait"],
  ];
  it.each(cases)("%s", async (_name, notice, path) => {
    server([notice]);
    const router = open();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await user.click(await bell("Сповіщення, нових: 1"));
    const dialog = await screen.findByRole("dialog", { name: "Сповіщення" });
    await user.click(within(dialog).getByRole("button", { name: new RegExp(notice.title.slice(-8)) }));
    expect(router.state.location.pathname).toBe(path);
    expect(screen.queryByRole("dialog", { name: "Сповіщення" })).not.toBeInTheDocument();
  });

  it("сповіщення без місця (ремукс) вікно не закриває й нікуди не веде", async () => {
    server([item({ kind: "remux", title: "✅ ремукс готовий", link: null })]);
    const router = open();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await user.click(await bell("Сповіщення, нових: 1"));
    const dialog = await screen.findByRole("dialog", { name: "Сповіщення" });
    expect(within(dialog).queryByRole("button", { name: /ремукс готовий/ })).not.toBeInTheDocument();
    expect(within(dialog).getByText("✅ ремукс готовий")).toBeVisible();
    expect(router.state.location.pathname).toBe("/");
  });
});

describe("дзвіночок: «Пошук готовий» і вікно пошуку", () => {
  const ready = (id: string) => item({ id: `r-${id}`, kind: "search_ready", title: `🔎 ${id}`, link: { kind: "search", id } });

  it("вікно цього пошуку відкрите — сповіщення нема й лічильник не росте", async () => {
    const state = server([]);
    open("/search/s1");
    await later(0);
    state.items = [ready("s1")];
    await later();
    await waitFor(() => { expect(calls).toContainEqual({ method: "DELETE", path: "/board/notifications/r-s1" }); });
    expect(await bell()).not.toHaveTextContent(/\d/);
  });

  it("вікно закрили — «Пошук готовий» чекає в дзвіночку", async () => {
    const state = server([]);
    const router = open("/search/s1");
    await later(0);
    await act(async () => { await router.navigate("/"); });
    state.items = [ready("s1")];
    await later();
    expect(await bell("Сповіщення, нових: 1")).toBeVisible();
    expect(calls.filter((c) => c.method === "DELETE")).toEqual([]);
  });

  it("відкрите вікно іншого пошуку не глушить сповіщення про цей", async () => {
    const state = server([]);
    open("/search/s2");
    await later(0);
    state.items = [ready("s1")];
    await later();
    expect(await bell("Сповіщення, нових: 1")).toBeVisible();
  });

  it("інші сповіщення про відкритий пошук (помилка додавання) лишаються", async () => {
    const state = server([]);
    open("/search/s1");
    await later(0);
    state.items = [item({ kind: "add_failed", title: "Роздача 1", link: { kind: "search", id: "s1" } })];
    await later();
    expect(await bell("Сповіщення, нових: 1")).toBeVisible();
  });
});
