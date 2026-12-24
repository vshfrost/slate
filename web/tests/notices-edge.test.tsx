import { act, render, screen } from "@testing-library/react";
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

describe("дзвіночок: межі", () => {
  it("усе прочитано — без лічильника", async () => {
    server([item({ unread: false })]);
    open();
    await later(0);
    expect(await bell()).not.toHaveTextContent(/\d/);
  });

  it("сервер не відповів — борда працює, лічильника нема", async () => {
    server([], { down: true });
    open();
    await later();
    expect(await bell()).not.toHaveTextContent(/\d/);
  });
});
