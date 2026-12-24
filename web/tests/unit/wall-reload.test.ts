import { afterEach, describe, expect, it, vi } from "vitest";

import { reloadWall } from "../../src/api";

const MAX_LIMIT = 200; // app/infrastructure/http/board_titles.py

afterEach(() => {
  vi.unstubAllGlobals();
});

const item = (n: number) => ({ id: `t${String(n)}`, title: `Тайтл ${String(n)}`, year: 2000, poster: null, available: false, downloading: null, watched: false });

// Сервер як справжній: понад 200 за раз — 422.
const serverWith = (total: number) =>
  vi.fn((input: string | URL | Request) => {
    const raw = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const query = new URL(raw, "http://slate.test").searchParams;
    const limit = Number(query.get("limit"));
    const offset = Number(query.get("offset"));
    if (limit > MAX_LIMIT) return Promise.resolve(new Response("{}", { status: 422 }));
    const items = Array.from({ length: Math.max(0, Math.min(limit, total - offset)) }, (_, i) => item(offset + i));
    return Promise.resolve(new Response(JSON.stringify({ items, total, unavailable: [] }), { status: 200 }));
  });

describe("перечитування підвантаженої стіни", () => {
  it("450 підвантажених тайтлів перечитуються частинами не більше 200, усі на місці й по порядку", async () => {
    vi.stubGlobal("fetch", serverWith(600));
    const page = await reloadWall(450, new AbortController().signal);
    expect(page?.items).toHaveLength(450);
    expect(page?.items.map((i) => i.id)).toEqual(Array.from({ length: 450 }, (_, n) => `t${String(n)}`));
    expect(page?.total).toBe(600);
  });

  it("48 підвантажених тайтлів — один запит", async () => {
    const fetchMock = serverWith(100);
    vi.stubGlobal("fetch", fetchMock);
    const page = await reloadWall(48, new AbortController().signal);
    expect(page?.items).toHaveLength(48);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
