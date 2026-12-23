import { fireEvent, render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { vi } from "vitest";

import { routes } from "../../src/routes";

export const GB = 1024 ** 3;

export type Call = { method: string; path: string; search: string; body: unknown };
export type Reply = Response | Error;
type Responder = (call: Call) => Reply | Promise<Reply>;

export const json = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

export const work = (extra: Record<string, unknown> = {}) => ({
  tmdb_id: 27205,
  kind: "movie",
  title: "Початок",
  year: 2010,
  poster: null,
  ...extra,
});

// Відповідь API файлу .torrent (docs/torrent-file.md).
export const view = (extra: Record<string, unknown> = {}) => ({
  id: "f1",
  name: "Inception.2010.2160p.UHD.BluRay",
  size: 26 * GB,
  files: [
    { path: "Inception.2010.mkv", size: 25 * GB },
    { path: "Inception.2010.uk.srt", size: 10 * 1024 ** 2 },
  ],
  fits: true,
  owned: null,
  work: work(),
  doubt: false,
  options: [work()],
  stage: "connecting",
  measured_mbps: null,
  bitrate_mbps: null,
  advice: null,
  why: null,
  reason: null,
  choice: null,
  auto: false,
  note: null,
  ...extra,
});

export const file = (name = "Inception.torrent", size = 4096) =>
  new File([new Uint8Array(size)], name, { type: "application/x-bittorrent" });

// Мережа — межа: підміняється лише fetch; кожен виклик запам'ятовується.
export function open(responder: Responder, path = "/") {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
      const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "http://slate.test");
      const call: Call = {
        method: init?.method ?? "GET",
        path: url.pathname,
        search: url.search,
        body: typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : (init?.body ?? null),
      };
      calls.push(call);
      const reply = await responder(call);
      if (reply instanceof Error) throw reply;
      return reply;
    }),
  );
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return { router, calls };
}

// Сервер файлу: приймає файл, далі віддає стани по черзі (останній повторюється).
export function server(states: Record<string, unknown>[], extra?: (call: Call) => Reply | undefined | Promise<Reply | undefined>) {
  const queue = states.map((state) => view(state));
  let last = queue[0] ?? view();
  return async (call: Call): Promise<Reply> => {
    if (call.method === "POST" && call.path === "/torrent-files") return json(queue.shift() ?? last, 201);
    if (call.method === "GET" && call.path === "/torrent-files/f1") {
      last = queue.shift() ?? last;
      return json(last);
    }
    return (await extra?.(call)) ?? json({ code: "not_found", message: "Нема" }, 404);
  };
}

export const dropOnPage = (files: File[], target: Element = document.body) => {
  const dataTransfer = { files, types: ["Files"] };
  fireEvent.dragEnter(target, { dataTransfer });
  fireEvent.dragOver(target, { dataTransfer });
  fireEvent.drop(target, { dataTransfer });
};

export const menu = () => screen.getByRole("navigation", { name: "Меню" });
// Вікно з уже прочитаним файлом: спершу воно показує «Читаємо файл…».
export async function torrentWindow() {
  const dialog = await screen.findByRole("dialog", { name: "Додати з .torrent" });
  await within(dialog).findByText(view().name);
  return dialog;
}
