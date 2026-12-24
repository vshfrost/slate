import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import css from "../src/styles.css?raw";
import { routes } from "../src/routes";

type Item = {
  id: string;
  title: string;
  year: number | null;
  poster: string | null;
  available: boolean;
  downloading: number | null;
  watched: boolean;
};
type Wall = { items: Item[]; total: number; unavailable: string[] };

const item = (n: number, patch: Partial<Item> = {}): Item => ({
  id: `w${String(n)}`,
  title: `Тайтл ${String(n)}`,
  year: 2020,
  poster: `/works/w${String(n)}/poster?size=small`,
  available: false,
  downloading: null,
  watched: false,
  ...patch,
});
const wall = (items: Item[], extra: Partial<Wall> = {}): Wall => ({ items, total: items.length, unavailable: [], ...extra });
const json = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

// Підмінений IntersectionObserver: тест сам каже, що нижній край стіни з'явився.
class FakeObserver {
  static all: FakeObserver[] = [];
  disconnected = false;
  observe = vi.fn();
  unobserve = vi.fn();
  takeRecords = () => [];
  constructor(private readonly callback: IntersectionObserverCallback) {
    FakeObserver.all.push(this);
  }
  disconnect = () => {
    this.disconnected = true;
  };
  fire() {
    this.callback([{ isIntersecting: true } as IntersectionObserverEntry], this as unknown as IntersectionObserver);
  }
}
const reachBottom = async (): Promise<void> => {
  // Спершу скинути відкладені ефекти: під навантаженням спостерігач може ще не існувати, і постріл летів би в порожнечу.
  await act(async () => {
    await Promise.resolve();
  });
  await act(() => {
    for (const observer of FakeObserver.all.filter((o) => !o.disconnected)) observer.fire();
    return Promise.resolve();
  });
};

type Responder = (url: URL) => Response | Error | Promise<Response | Error>;
const requests: URL[] = [];

function open(responder: Responder) {
  requests.length = 0;
  FakeObserver.all = [];
  vi.stubGlobal("IntersectionObserver", FakeObserver);
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | URL | Request) => {
      const raw = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const url = new URL(raw, "http://slate.test");
      // Дзвіночок опитує сервер сам; ці тести його не перевіряють і його запитів не рахують.
      if (url.pathname.startsWith("/board/notifications")) return new Response(null, { status: 404 });
      requests.push(url);
      const reply = await responder(url);
      if (reply instanceof Error) throw reply;
      return reply;
    }),
  );
  render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/"] })} />);
}

// Відповідь з готовим списком: бере limit і offset з адреси, як справжній API.
const pages =
  (all: Item[], extra: Partial<Wall> = {}): Responder =>
  (url) => {
    const limit = Number(url.searchParams.get("limit"));
    const offset = Number(url.searchParams.get("offset"));
    return json({ items: all.slice(offset, offset + limit), total: all.length, unavailable: [], ...extra });
  };

const card = (title: string) => screen.findByRole("link", { name: new RegExp(title) });

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const REFRESH_MS = 5000;
const passRefresh = (): Promise<unknown> => act(() => vi.advanceTimersByTimeAsync(REFRESH_MS));

describe("стіна: що на ній", () => {
  it("заголовок розділу є завжди, тайтли — посиланнями на картку в порядку відповіді", async () => {
    open(() => json(wall([item(1, { title: "Дюна", id: "a1" }), item(2, { title: "Матриця", id: "b2" })])));
    expect(await screen.findByRole("heading", { level: 1, name: "Тайтли" })).toBeInTheDocument();
    const links = within(screen.getByRole("list", { name: "Тайтли" })).getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual(["/title/a1", "/title/b2"]);
    expect(links[0]).toHaveAccessibleName(/Дюна/);
    expect(links[1]).toHaveAccessibleName(/Матриця/);
  });

  it("перша частина — 48 тайтлів: limit=48 і offset=0", async () => {
    open(pages([item(1)]));
    await card("Тайтл 1");
    expect(requests[0]?.pathname).toBe("/board/titles");
    expect(requests[0]?.searchParams.get("limit")).toBe("48");
    expect(requests[0]?.searchParams.get("offset")).toBe("0");
  });

  it("постер береться з адреси відповіді й не дублює назву для читача екрана", async () => {
    open(() => json(wall([item(1, { title: "Дюна", poster: "/works/d/poster?size=small" })])));
    const link = await card("Дюна");
    const poster = within(link).getByRole("presentation");
    expect(poster).toHaveAttribute("src", "/works/d/poster?size=small");
  });

  it("постера нема → заглушка «Без постера» і назва в тексті картки", async () => {
    open(() => json(wall([item(1, { title: "Дюна", poster: null })])));
    const link = await card("Дюна");
    expect(within(link).getByAltText("Без постера")).toBeInTheDocument();
    expect(within(link).getByText("Дюна")).toBeInTheDocument();
  });

  it("назва тайтла є текстом картки: CSS показує її лише при наведенні чи фокусі", async () => {
    open(() => json(wall([item(1, { title: "Дюна" })])));
    const link = await card("Дюна");
    expect(within(link).getByText("Дюна")).toHaveClass("wall-title");
  });

  it("порожня стіна → «Тут поки нічого немає»", async () => {
    open(() => json(wall([])));
    expect(await screen.findByRole("status")).toHaveTextContent("Тут поки нічого немає");
    expect(screen.getByRole("heading", { level: 1, name: "Тайтли" })).toBeInTheDocument();
  });
});

describe("стіна: значки", () => {
  it("доступно, скачується з відсотком і переглянуто — одночасно, кожен з текстом для читача екрана", async () => {
    open(() => json(wall([item(1, { title: "Дюна", available: true, downloading: 42, watched: true })])));
    const link = await card("Дюна");
    expect(within(link).getByRole("img", { name: "Доступно" })).toBeInTheDocument();
    expect(within(link).getByRole("img", { name: "Скачується, 42%" })).toBeInTheDocument();
    expect(within(link).getByRole("img", { name: "Переглянуто" })).toBeInTheDocument();
    expect(link).toHaveAccessibleName(/Скачується, 42%/);
  });

  it("лише переглянуто → лише один значок", async () => {
    open(() => json(wall([item(1, { title: "Дюна", watched: true })])));
    const link = await card("Дюна");
    expect(within(link).getAllByRole("img").map((img) => img.getAttribute("aria-label"))).toEqual(["Переглянуто"]);
  });

  it("без стану → без значків", async () => {
    open(() => json(wall([item(1, { title: "Дюна" })])));
    const link = await card("Дюна");
    expect(within(link).queryAllByRole("img")).toEqual([]);
  });

  it("«ще виходить» на стіні не показується: значків листа очікування нема", async () => {
    open(() => json(wall([item(1, { title: "Дюна", available: true, downloading: 10, watched: true })])));
    await card("Дюна");
    for (const name of ["Ще чекаємо", "Знайдено", "Додано з листа очікування"]) {
      expect(screen.queryByRole("img", { name })).not.toBeInTheDocument();
    }
  });
});

describe("стіна: підвантаження під час прокрутки", () => {
  const hundred = Array.from({ length: 100 }, (_, n) => item(n + 1));

  it("нижній край → наступна частина дописується до наявних", async () => {
    open(pages(hundred));
    await card("Тайтл 1$");
    expect(within(screen.getByRole("list", { name: "Тайтли" })).getAllByRole("link")).toHaveLength(48);
    await reachBottom();
    await card("Тайтл 49$");
    expect(requests.map((r) => r.searchParams.get("offset"))).toEqual(["0", "48"]);
    expect(screen.getByRole("link", { name: /Тайтл 1$/ })).toBeInTheDocument();
  });

  it("усе завантажено → більше не питає", async () => {
    open(pages(hundred));
    await card("Тайтл 1$");
    await reachBottom();
    await card("Тайтл 49$");
    await reachBottom();
    await card("Тайтл 100$");
    await reachBottom();
    await reachBottom();
    expect(requests.map((r) => r.searchParams.get("offset"))).toEqual(["0", "48", "96"]);
  });

  it("короткий список → наступної частини не просить", async () => {
    open(pages([item(1), item(2)]));
    await card("Тайтл 1$");
    await reachBottom();
    expect(requests).toHaveLength(1);
  });

  it("збій наступної частини → наявне лишається, є «Повторити», і повтор дописує частину", async () => {
    let fail = true;
    open((url) => {
      if (url.searchParams.get("offset") === "48" && fail) return json({ code: "internal_error" }, 500);
      return pages(hundred)(url);
    });
    await card("Тайтл 1$");
    await reachBottom();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Не вдалося підвантажити");
    expect(screen.getByRole("link", { name: /Тайтл 48$/ })).toBeInTheDocument();
    fail = false;
    await userEvent.setup().click(within(alert).getByRole("button", { name: "Повторити" }));
    await card("Тайтл 49$");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("стіна: фонове оновлення", () => {
  it("низ стіни досягнуто під час фонового оновлення → наступна частина підвантажується без нової прокрутки", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const hundred = Array.from({ length: 100 }, (_, n) => item(n + 1));
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    let fromStart = 0;
    open(async (url) => {
      // Другий запит від початку стіни — фонове оновлення: відповідь чекає, доки тест її не відпустить.
      if (url.searchParams.get("offset") === "0" && ++fromStart === 2) await held;
      return pages(hundred)(url);
    });
    await card("Тайтл 1$");
    await passRefresh();
    expect(requests.map((r) => r.searchParams.get("offset"))).toEqual(["0", "0"]);
    await reachBottom();
    await act(() => {
      release();
      return Promise.resolve();
    });
    await waitFor(() => {
      expect(requests.map((r) => r.searchParams.get("offset"))).toEqual(["0", "0", "48"]);
    });
    await waitFor(() => {
      expect(within(screen.getByRole("list", { name: "Тайтли" })).getAllByRole("link")).toHaveLength(96);
    });
  });

  it("стіна була порожня, тайтл додали → він з'являється без перезавантаження сторінки", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const all: Item[] = [];
    open(pages(all));
    expect(await screen.findByText("Тут поки нічого немає")).toBeInTheDocument();
    all.push(item(1, { title: "Дюна" }));
    await passRefresh();
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: /Дюна/ })).toBeInTheDocument();
    });
  });

  it("зі стіни зник останній тайтл → «Тут поки нічого немає»", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const all = [item(1, { title: "Дюна" })];
    open(pages(all));
    await card("Дюна");
    all.length = 0;
    await passRefresh();
    await waitFor(() => {
      expect(screen.queryByText("Тут поки нічого немає")).toBeInTheDocument();
    });
    expect(screen.queryByRole("link", { name: /Дюна/ })).not.toBeInTheDocument();
  });
});

describe("стіна: збої сервісів і API", () => {
  it("TorrServer мовчить → стіна на місці, збій названо", async () => {
    open(() => json(wall([item(1, { title: "Дюна" })], { unavailable: ["torrserver"] })));
    await card("Дюна");
    expect(screen.getByText(/TorrServer не відповідає/)).toBeVisible();
    expect(screen.queryByText(/qBittorrent не відповідає/)).not.toBeInTheDocument();
  });

  it("qBittorrent мовчить → стіна на місці, збій названо", async () => {
    open(() => json(wall([item(1, { title: "Дюна" })], { unavailable: ["qbittorrent"] })));
    await card("Дюна");
    expect(screen.getByText(/qBittorrent не відповідає/)).toBeVisible();
    expect(screen.queryByText(/TorrServer не відповідає/)).not.toBeInTheDocument();
  });

  it("обидва мовчать → названо обидва", async () => {
    open(() => json(wall([item(1, { title: "Дюна" })], { unavailable: ["torrserver", "qbittorrent"] })));
    await card("Дюна");
    expect(screen.getByText(/TorrServer не відповідає/)).toBeVisible();
    expect(screen.getByText(/qBittorrent не відповідає/)).toBeVisible();
  });

  it("усе працює → про збої нічого", async () => {
    open(() => json(wall([item(1, { title: "Дюна" })])));
    await card("Дюна");
    expect(screen.queryByText(/не відповідає/)).not.toBeInTheDocument();
  });

  it("API мовчить → «Не вдалося завантажити» з «Повторити», і повтор показує стіну", async () => {
    let calls = 0;
    open(() => {
      calls += 1;
      return calls === 1 ? new TypeError("Failed to fetch") : json(wall([item(1, { title: "Дюна" })]));
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("Не вдалося завантажити");
    await userEvent.setup().click(screen.getByRole("button", { name: "Повторити" }));
    await card("Дюна");
  });
});

// Правило за точним списком селекторів: стіна пишеться у `styles.css` як текст, тож перевіряємо його як текст.
function block(selector: string): string {
  const bare = css.replace(/\/\*[\s\S]*?\*\//g, "");
  for (const [, list = "", body = ""] of bare.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    if (list.split(",").some((s) => s.trim() === selector)) return body;
  }
  return "";
}

function mediaBlock(condition: string): string {
  const start = css.indexOf(`@media (${condition})`);
  if (start < 0) return "";
  const open = css.indexOf("{", start);
  let depth = 0;
  for (let i = open; i < css.length; i += 1) {
    if (css[i] === "{") depth += 1;
    if (css[i] === "}" && --depth === 0) return css.slice(open + 1, i);
  }
  return "";
}

describe("стіна: вигляд з макета (docs/web-board)", () => {
  it("6 колонок без проміжків від 1024 px, 8 — від 1101 px", () => {
    expect(block(".wall")).toContain("display: grid");
    expect(block(".wall")).toContain("grid-template-columns: repeat(6, minmax(0, 1fr))");
    expect(block(".wall")).toMatch(/gap:\s*0/);
    expect(block(".wall")).not.toContain("1fr)) 1fr");
    expect(block(".wall")).not.toMatch(/gap:\s*[1-9]/);
    expect(mediaBlock("min-width: 1101px")).toContain(".wall");
    expect(mediaBlock("min-width: 1101px")).toContain("repeat(8, minmax(0, 1fr))");
  });

  it("постер 2:3, на всю картку, без заокруглень", () => {
    expect(block(".wall-card")).toContain("aspect-ratio: 2 / 3");
    expect(block(".wall-poster")).toContain("object-fit: cover");
    expect(block(".wall-poster")).not.toContain("border-radius");
    expect(block(".wall-card")).not.toContain("border-radius");
  });

  it("у спокої холодний дуотон, а наведення й фокус повертають колір і збільшують до 1,075", () => {
    expect(block(".wall-poster")).toContain("grayscale(1)");
    for (const state of [":hover", ":focus-visible"]) {
      const hover = block(`.wall-card${state} .wall-poster`);
      expect(hover).toContain("scale(1.075)");
      expect(hover).toContain("filter: none");
    }
  });

  it("назву видно лише при наведенні чи фокусі", () => {
    expect(block(".wall-title")).toContain("opacity: 0");
    for (const state of [":hover", ":focus-visible"]) {
      expect(block(`.wall-card${state} .wall-title`)).toContain("opacity: 1");
    }
  });

  it("значки внизу ліворуч, відступ 9 px, проміжок 4 px, при наведенні зникають, але лишаються в тексті", () => {
    const badges = block(".wall-badges");
    expect(badges).toContain("left: 9px");
    expect(badges).toContain("bottom: 9px");
    expect(badges).toContain("gap: 4px");
    for (const state of [":hover", ":focus-visible"]) {
      const hidden = block(`.wall-card${state} .wall-badges`);
      expect(hidden).toContain("opacity: 0");
      expect(hidden).not.toContain("display: none");
    }
  });

  it("фокус на картці видно контуром", () => {
    expect(block(".wall-card:focus-visible")).toMatch(/outline/);
  });
});
