import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { routes } from "../src/routes";
import { cardOf, json, type TitleCard } from "./support/title";

afterEach(() => {
  vi.unstubAllGlobals();
});

type Item = {
  id: string;
  title: string;
  year: number | null;
  season: number | null;
  kind: "movie" | "tv";
  poster: string | null;
  added_at: string;
};
const item = (patch: Partial<Item> = {}): Item => ({
  id: "w1",
  title: "Початок",
  year: 2010,
  season: null,
  kind: "movie",
  poster: "/board/waitlist/w1/poster",
  added_at: "2026-01-02T10:00:00Z",
  ...patch,
});

type Call = { method: string; path: string; body: unknown };
type Req = { url: URL; method: string };
type Responder = (request: Req) => Response | Promise<Response>;
const calls: Call[] = []; // усе, що не читання: його шле людина
const requests: URL[] = [];

// Борда на підміненій мережі; відповідач бачить і метод запиту.
function openAt(path: string, responder: Responder) {
  calls.length = 0;
  requests.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
      const raw = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const url = new URL(raw, "http://slate.test");
      const method = init?.method ?? "GET";
      requests.push(url);
      if (method !== "GET") calls.push({ method, path: url.pathname, body: typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined });
      return responder({ url, method });
    }),
  );
  return render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: [path] })} />);
}

const notFound = () => new Response(null, { status: 404 });
// Відповідач розділу: список віддає вказаний, решту — `extra`.
const server = (items: Item[], extra: Responder = notFound): Responder => (request) => {
  if (request.url.pathname === "/board/waitlist" && request.method === "GET") return json({ items });
  return extra(request);
};
const open = async (responder: Responder) => {
  openAt("/wait", responder);
  await screen.findByRole("heading", { level: 1, name: "Лист очікування" });
};

describe("лист очікування: список", () => {
  it("рядок має постер, назву, рік і дату додавання", async () => {
    await open(server([item()]));
    const row = (await screen.findByText("Початок")).closest("li");
    if (row === null) throw new Error("нема рядка");
    expect(within(row).getByRole("img", { name: "Початок" })).toHaveAttribute("src", "/board/waitlist/w1/poster");
    expect(within(row).getByText("2010")).toBeInTheDocument();
    expect(within(row).getByText(/2 січня 2026/)).toBeInTheDocument();
  });

  it("серіал показує сезон, фільм — ні", async () => {
    await open(server([item(), item({ id: "w2", title: "Дюна: Пророцтво", year: 2024, season: 2, kind: "tv", poster: null })]));
    await screen.findByText("Дюна: Пророцтво");
    expect(screen.getByText("Сезон 2")).toBeInTheDocument();
    expect(screen.queryByText(/Сезон 1/)).not.toBeInTheDocument();
  });

  it("нема постера → заглушка «Без постера»", async () => {
    await open(server([item({ poster: null })]));
    expect(await screen.findByAltText("Без постера")).toBeInTheDocument();
  });

  it("порожній лист: «Лист порожній», а форма додавання лишається", async () => {
    await open(server([]));
    expect(await screen.findByText("Лист очікування порожній")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Назва" })).toBeInTheDocument();
  });
});

const proposal = (body: unknown): Responder => ({ url }) => {
  if (url.pathname === "/board/waitlist/proposal") return json(body);
  return json({ status: "added", message: null });
};
const confirmWork = { tmdb_id: 27205, kind: "movie", title: "Inception", year: 2010, poster: null };
const ask = async (query: string) => {
  await userEvent.type(await screen.findByRole("textbox", { name: "Назва" }), query);
  await userEvent.click(screen.getByRole("button", { name: "Знайти" }));
};

describe("лист очікування: додати за назвою", () => {
  it("питає, чи це той твір, і лише після «Так» додає", async () => {
    await open(server([], proposal({ status: "confirm", work: confirmWork, season: null })));
    await ask("Inception");
    expect(await screen.findByText("Inception (2010)")).toBeInTheDocument();
    expect(screen.getByText("Це той фільм?")).toBeInTheDocument();
    expect(calls).toEqual([]);
    expect(requests.some((u) => u.pathname === "/board/waitlist/proposal" && u.searchParams.get("query") === "Inception")).toBe(true);

    await userEvent.click(screen.getByRole("button", { name: "Так" }));
    expect(await screen.findByText("Додано в лист очікування")).toBeInTheDocument();
    expect(calls).toEqual([{ method: "POST", path: "/board/waitlist", body: { query: "Inception", tmdb_id: 27205, kind: "movie" } }]);
  });

  it("серіал: «Чекаємо сезон N»", async () => {
    const work = { ...confirmWork, kind: "tv", title: "Дюна: Пророцтво", year: 2024 };
    await open(server([], proposal({ status: "confirm", work, season: 2 })));
    await ask("Дюна: Пророцтво");
    expect(await screen.findByText("Чекаємо сезон 2")).toBeInTheDocument();
    expect(screen.getByText("Це той серіал?")).toBeInTheDocument();
  });

  it("«Ні» нічого не додає", async () => {
    await open(server([], proposal({ status: "confirm", work: confirmWork, season: null })));
    await ask("Inception");
    await userEvent.click(await screen.findByRole("button", { name: "Ні" }));
    expect(calls).toEqual([]);
    expect(screen.queryByText("Це той фільм?")).not.toBeInTheDocument();
  });

  it("точного збігу нема → варіанти й «Жоден»; варіант і є підтвердження", async () => {
    const other = { ...confirmWork, tmdb_id: 90228, title: "Дюна: Пророцтво", kind: "tv", year: 2024 };
    await open(server([], proposal({ status: "choose", options: [{ ...confirmWork, tmdb_id: 438631, title: "Дюна", year: 2021 }, other] })));
    await ask("Дюна");
    expect(await screen.findByText("Точного збігу нема. Який твір чекаємо?")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Жоден" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Дюна: Пророцтво (2024)" }));
    await screen.findByText("Додано в лист очікування");
    expect(calls).toEqual([{ method: "POST", path: "/board/waitlist", body: { query: "Дюна", tmdb_id: 90228, kind: "tv" } }]);
  });

  it("той самий твір удруге → «вже чекаємо»", async () => {
    await open(
      server([item()], ({ url }) => {
        if (url.pathname === "/board/waitlist/proposal") return json({ status: "confirm", work: confirmWork, season: null });
        return json({ status: "already", message: null });
      }),
    );
    await ask("Inception");
    await userEvent.click(await screen.findByRole("button", { name: "Так" }));
    expect(await screen.findByText("Цей твір уже чекаємо")).toBeInTheDocument();
  });

  it("каталог мовчить → «не додано» з причиною, нічого не відправлено", async () => {
    await open(server([], proposal({ status: "catalog_down", message: "Каталог не відповідає — у лист не додано. Спробуй пізніше." })));
    await ask("Inception");
    expect(await screen.findByRole("alert")).toHaveTextContent("Каталог не відповідає — у лист не додано. Спробуй пізніше.");
    expect(calls).toEqual([]);
  });

  it("каталог не знає твору → «не додано» з причиною", async () => {
    await open(server([], proposal({ status: "unknown", message: "Каталог не знає такого твору — у лист не додано." })));
    await ask("Вигадка");
    expect(await screen.findByRole("alert")).toHaveTextContent("Каталог не знає такого твору — у лист не додано.");
  });

  it("після додавання список читається знову", async () => {
    await open(server([], proposal({ status: "confirm", work: confirmWork, season: null })));
    await ask("Inception");
    await userEvent.click(await screen.findByRole("button", { name: "Так" }));
    await screen.findByText("Додано в лист очікування");
    await waitFor(() => { expect(requests.filter((u) => u.pathname === "/board/waitlist").length).toBeGreaterThanOrEqual(2); });
  });
});

describe("лист очікування: прибрати", () => {
  const removable = () => server([item()], () => new Response(null, { status: 204 }));

  it("питає підтвердження і нічого не робить до «Прибрати»", async () => {
    await open(removable());
    await userEvent.click(await screen.findByRole("button", { name: "Прибрати «Початок»" }));
    expect(await screen.findByText(/Прибрати «Початок» з листа очікування\?/)).toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it("підтвердження → запит і запис зникає зі списку", async () => {
    const responder = removable();
    await open(responder);
    await userEvent.click(await screen.findByRole("button", { name: "Прибрати «Початок»" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Прибрати" }));
    await waitFor(() => { expect(calls).toEqual([{ method: "DELETE", path: "/board/waitlist/w1", body: undefined }]); });
  });

  it("«Скасувати» лишає запис і нічого не шле", async () => {
    await open(removable());
    await userEvent.click(await screen.findByRole("button", { name: "Прибрати «Початок»" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Скасувати" }));
    expect(calls).toEqual([]);
    expect(screen.getByText("Початок")).toBeInTheDocument();
  });
});

// --- Знайдене на стіні й у картці ---

type Wall = { id: string; title: string; year: number | null; poster: string | null; available: boolean; downloading: number | null; watched: boolean; found?: boolean; wishlist?: boolean };
const wallItem = (patch: Partial<Wall> = {}): Wall => ({
  id: "t1",
  title: "Матриця",
  year: 1999,
  poster: "/board/waitlist/w1/poster",
  available: false,
  downloading: null,
  watched: false,
  found: false,
  wishlist: false,
  ...patch,
});
const wallOf = (items: Wall[]): Responder => ({ url }) => {
  if (url.pathname === "/board/titles") return json({ items, total: items.length, unavailable: [] });
  return new Response(null, { status: 404 });
};

describe("стіна: значки листа", () => {
  it("знайдене — значок «Знайдено», без «Додано з листа очікування»", async () => {
    openAt("/", wallOf([wallItem({ found: true })]));
    const tile = (await screen.findByText("Матриця")).closest("a, li, article, div");
    if (tile === null) throw new Error("нема плитки");
    expect(await screen.findByRole("img", { name: "Знайдено" })).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Додано з листа очікування" })).not.toBeInTheDocument();
  });

  it("додане з листа — значок «Додано з листа очікування» лишається", async () => {
    openAt("/", wallOf([wallItem({ wishlist: true, available: true })]));
    expect(await screen.findByRole("img", { name: "Додано з листа очікування" })).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Знайдено" })).not.toBeInTheDocument();
  });

  it("звичайний тайтл без значків листа", async () => {
    openAt("/", wallOf([wallItem()]));
    await screen.findByText("Матриця");
    expect(screen.queryByRole("img", { name: "Знайдено" })).not.toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Додано з листа очікування" })).not.toBeInTheDocument();
  });
});

type FoundRow = { n: number; quality: string; ua: boolean; size: number; seeders: number | null };
const foundCard = (rows: FoundRow[] = [{ n: 1, quality: "2160p WEB-DL", ua: true, size: 40_000_000_000, seeders: 12 }]): TitleCard & { found: { id: string; rows: FoundRow[] }; wishlist: boolean } => ({
  ...cardOf({ id: "t1", title: "Матриця", year: 1999, available: false, releases: [], history: [], origin: "watched" }),
  found: { id: "w1", rows },
  wishlist: false,
});
const cardServer = (card: unknown, extra: Responder = () => json({})): Responder => (request) => {
  if (request.url.pathname === "/board/titles/t1") return json(card);
  if (request.url.pathname === "/board/titles") return json({ items: [wallItem({ found: true })], total: 1, unavailable: [] });
  return extra(request);
};
const openCard = async (card: unknown, extra?: Responder) => {
  openAt("/title/t1", cardServer(card, extra));
  await screen.findByRole("heading", { level: 1, name: "Матриця" });
};

describe("картка знайденого", () => {
  it("значок «Знайдено» і три дії: «Стрімити», «Скачати», «Ще чекаємо»", async () => {
    await openCard(foundCard());
    expect(screen.getByRole("img", { name: "Знайдено" })).toBeInTheDocument();
    expect(screen.getByText("2160p WEB-DL")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Стрімити" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Скачати" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ще чекаємо" })).toBeInTheDocument();
  });

  it("«Стрімити» ставить роздачу й каже, що додаємо", async () => {
    await openCard(foundCard(), () => json({ status: "adding" }, 202));
    await userEvent.click(screen.getByRole("button", { name: "Стрімити" }));
    expect(await screen.findByText(/Додаємо/)).toBeInTheDocument();
    expect(calls).toEqual([{ method: "POST", path: "/board/waitlist/w1/rows/1", body: { action: "stream" } }]);
  });

  it("«Скачати» шле дію скачування", async () => {
    await openCard(foundCard(), () => json({ status: "adding" }, 202));
    await userEvent.click(screen.getByRole("button", { name: "Скачати" }));
    await screen.findByText(/Додаємо/);
    expect(calls).toEqual([{ method: "POST", path: "/board/waitlist/w1/rows/1", body: { action: "download" } }]);
  });

  it("кілька роздач: у кожної свої «Стрімити» і «Скачати» за її номером", async () => {
    await openCard(
      foundCard([
        { n: 1, quality: "2160p WEB-DL", ua: true, size: 40_000_000_000, seeders: 12 },
        { n: 2, quality: "1080p BDRip", ua: false, size: 9_000_000_000, seeders: null },
      ]),
      () => json({ status: "adding" }, 202),
    );
    const second = screen.getByText("1080p BDRip").closest("li");
    if (second === null) throw new Error("нема рядка");
    await userEvent.click(within(second).getByRole("button", { name: "Скачати" }));
    await screen.findByText(/Додаємо/);
    expect(calls).toEqual([{ method: "POST", path: "/board/waitlist/w1/rows/2", body: { action: "download" } }]);
  });

  it("«Ще чекаємо» повертає запис у лист і прибирає дії", async () => {
    await openCard(foundCard(), () => new Response(null, { status: 204 }));
    await userEvent.click(screen.getByRole("button", { name: "Ще чекаємо" }));
    expect(await screen.findByText("Повернено в лист очікування")).toBeInTheDocument();
    expect(calls).toEqual([{ method: "POST", path: "/board/waitlist/w1/keep", body: undefined }]);
    expect(screen.queryByRole("button", { name: "Стрімити" })).not.toBeInTheDocument();
  });

  it("запис уже зник (409/404) → пояснення, а не мовчання", async () => {
    await openCard(foundCard(), () => json({ code: "not_found", message: "Запису вже нема в листі" }, 404));
    await userEvent.click(screen.getByRole("button", { name: "Скачати" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Запису вже нема в листі");
  });

  it("картка без знайденого не має цих дій", async () => {
    await openCard({ ...foundCard(), found: null });
    expect(screen.queryByRole("button", { name: "Ще чекаємо" })).not.toBeInTheDocument();
  });

  it("додане з листа — значок лишається й у картці", async () => {
    await openCard({ ...foundCard(), found: null, wishlist: true, available: true });
    expect(screen.getByRole("img", { name: "Додано з листа очікування" })).toBeInTheDocument();
  });
});
