import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { routes } from "../src/routes";

const GB = 1024 ** 3;

type Call = { method: string; path: string; body: unknown };
type Reply = Response | Error;
type Responder = (call: Call) => Reply | Promise<Reply>;

const json = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const row = (n: number, quality: string, source: string, extra: Record<string, unknown> = {}) => ({
  n,
  mark: null,
  quality,
  source,
  badge: null,
  best_download: false,
  action: "stream",
  reason: "стрім",
  warning: null,
  have_mbps: 150,
  need_mbps: 17.9,
  size: 20 * GB,
  added: null,
  title: null,
  checked: true,
  ua: true,
  ...extra,
});

const view = (extra: Record<string, unknown> = {}) => ({
  id: "abc",
  query: "Дюна",
  title: "Дюна: Частина друга",
  year: 2024,
  poster: null,
  status: "ready",
  checked: 5,
  total: 5,
  message: null,
  notes: [],
  on_tv: null,
  can_wait: true,
  groups: [],
  best_download: null,
  others: [],
  ...extra,
});

const STABLE = "Найстабільніший стрім";
const ukrainian = row(1, "4K Dolby Vision", "WEB-DL", { mark: "stream", badge: STABLE });
const english = row(3, "4K HDR10", "WEB-DL", { mark: "stream", badge: STABLE });
const pauses = row(2, "1080p", "WEB-DL", { warning: "Можливі паузи: запас швидкості невеликий", reason: "стрім, дай буфер", have_mbps: 27 });
const download = row(4, "1080p", "BDRip", { action: "download", reason: "скачати ~5 год", have_mbps: 9, best_download: true });
const unchecked = row(5, "720p", "WEB-DL", { action: "ask", reason: "не вдалося перевірити", checked: false, badge: null });

const READY = view({
  groups: [
    { language: "ukr", heading: "Українською", rows: [ukrainian] },
    { language: "eng", heading: "Англійською", rows: [english] },
  ],
  best_download: download,
  others: [pauses, download, unchecked],
});

// Мережа — межа: підміняється лише fetch; кожен виклик запам'ятовується.
function open(path: string, responder: Responder) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const call: Call = {
        method: init?.method ?? "GET",
        path: new URL(url, "http://slate.test").pathname,
        body: typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : null,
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

const menu = () => screen.getByRole("navigation", { name: "Меню" });
const results = () => screen.findByRole("dialog", { name: /Дюна/ });
const line = (name: string) => screen.getByRole("listitem", { name });

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("поле пошуку", () => {
  it("лупа в меню відкриває поле з підписом і кнопку «Знайти в мережі»", async () => {
    open("/", () => json([]));
    const user = userEvent.setup();
    await user.click(within(menu()).getByRole("button", { name: "Пошук" }));
    const dialog = screen.getByRole("dialog", { name: "Пошук" });
    expect(within(dialog).getByRole("textbox", { name: "Що шукати" })).toHaveFocus();
    expect(within(dialog).getByRole("button", { name: "Знайти в мережі" })).toBeVisible();
  });

  it("саме введення тексту нічого не питає в мережі", async () => {
    const { calls } = open("/", () => json([]));
    const user = userEvent.setup();
    await user.click(within(menu()).getByRole("button", { name: "Пошук" }));
    const before = calls.length;
    await user.type(screen.getByRole("textbox", { name: "Що шукати" }), "Дюна");
    expect(calls).toHaveLength(before);
  });

  it("кнопка «Знайти в мережі» запускає пошук і веде на його адресу", async () => {
    const { router, calls } = open("/", ({ method, path }) =>
      method === "POST" && path === "/board/searches" ? json({ id: "abc" }, 202) : json(view()),
    );
    const user = userEvent.setup();
    await user.click(within(menu()).getByRole("button", { name: "Пошук" }));
    await user.type(screen.getByRole("textbox", { name: "Що шукати" }), "Дюна");
    await user.click(screen.getByRole("button", { name: "Знайти в мережі" }));
    await waitFor(() => { expect(router.state.location.pathname).toBe("/search/abc"); });
    expect(calls.find((c) => c.method === "POST")).toEqual({ method: "POST", path: "/board/searches", body: { query: "Дюна" } });
  });

  it("Enter у полі теж запускає пошук", async () => {
    const { router, calls } = open("/", ({ method }) => (method === "POST" ? json({ id: "abc" }, 202) : json(view())));
    const user = userEvent.setup();
    await user.click(within(menu()).getByRole("button", { name: "Пошук" }));
    await user.type(screen.getByRole("textbox", { name: "Що шукати" }), "Дюна{Enter}");
    await waitFor(() => { expect(router.state.location.pathname).toBe("/search/abc"); });
    expect(calls.filter((c) => c.method === "POST")).toHaveLength(1);
  });

  it("порожнє поле: Enter і кнопка нічого не шлють", async () => {
    const { calls } = open("/", () => json([]));
    const user = userEvent.setup();
    await user.click(within(menu()).getByRole("button", { name: "Пошук" }));
    const before = calls.length;
    await user.type(screen.getByRole("textbox", { name: "Що шукати" }), "   {Enter}");
    expect(screen.getByRole("button", { name: "Знайти в мережі" })).toBeDisabled();
    expect(calls).toHaveLength(before);
  });

  it("сервер відмовив — текст помилки біля поля, вікно лишається", async () => {
    open("/", ({ method }) => (method === "POST" ? json({ code: "invalid_value", message: "Напиши, що шукати" }, 422) : json([])));
    const user = userEvent.setup();
    await user.click(within(menu()).getByRole("button", { name: "Пошук" }));
    await user.type(screen.getByRole("textbox", { name: "Що шукати" }), "Дюна{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Напиши, що шукати");
    expect(screen.getByRole("dialog", { name: "Пошук" })).toBeVisible();
  });
});

describe("пошук у мережі: стан", () => {
  it("оновлення сторінки: пошук читається за адресою", async () => {
    const { calls } = open("/search/abc", () => json(READY));
    await results();
    expect(calls[0]).toEqual({ method: "GET", path: "/board/searches/abc", body: null });
  });

  it("шукає — «Шукаю в мережі…», потім «Перевірено N зі M» зі смугою", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const replies = [view({ status: "searching", checked: 0, total: 0 }), view({ status: "checking", checked: 2, total: 5 }), view({ status: "ready", checked: 5, total: 5 })];
    open("/search/abc", () => json(replies.shift() ?? READY));
    expect(await screen.findByText("Шукаю в мережі…")).toBeVisible();
    await act(() => vi.advanceTimersByTimeAsync(3000));
    expect(await screen.findByText("Перевірено 2 зі 5")).toBeVisible();
    expect(screen.getByRole("progressbar", { name: "Перевірено" })).toHaveAttribute("aria-valuenow", "40");
    await act(() => vi.advanceTimersByTimeAsync(3000));
    await waitFor(() => { expect(screen.queryByText(/Перевірено/)).not.toBeInTheDocument(); });
  });

  it("готовий пошук більше не опитується", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { calls } = open("/search/abc", () => json(READY));
    await results();
    await act(() => vi.advanceTimersByTimeAsync(10_000));
    expect(calls.filter((c) => c.method === "GET")).toHaveLength(1);
  });

  it("один запит стану не вдався → результати лишаються, опитування триває з тим самим інтервалом", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const replies: Reply[] = [
      json(view({ status: "checking", checked: 2, total: 5 })),
      new TypeError("Failed to fetch"),
      json(view({ status: "checking", checked: 4, total: 5 })),
    ];
    const { calls } = open("/search/abc", () => replies.shift() ?? json(READY));
    expect(await screen.findByText("Перевірено 2 зі 5")).toBeVisible();
    await act(() => vi.advanceTimersByTimeAsync(2000));
    expect(calls).toHaveLength(2);
    expect(screen.queryByText("Перевірено 2 зі 5")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(calls).toHaveLength(2);
    await act(() => vi.advanceTimersByTimeAsync(1500));
    expect(calls).toHaveLength(3);
    expect(await screen.findByText("Перевірено 4 зі 5")).toBeVisible();
  });

  it("перше завантаження не вдалося → помилка й «Повторити», і повтор показує пошук", async () => {
    const replies: Reply[] = [new TypeError("Failed to fetch")];
    open("/search/abc", () => replies.shift() ?? json(READY));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Не вдалося завантажити");
    await userEvent.setup().click(within(alert).getByRole("button", { name: "Повторити" }));
    expect(await results()).toBeVisible();
  });

  it("пошук не знайдено (404) — зрозумілий текст і лист очікування не пропонується", async () => {
    open("/search/abc", () => json({ code: "not_found" }, 404));
    expect(await screen.findByText("Пошук застарів або не знайдений. Повтори пошук.")).toBeVisible();
  });

  it("збій пошуку — текст помилки", async () => {
    open("/search/abc", () => json(view({ status: "failed", message: "Пошук не вдався: Prowlarr не відповідає. Спробуй пізніше." })));
    expect(await screen.findByRole("alert")).toHaveTextContent("Пошук не вдався: Prowlarr не відповідає. Спробуй пізніше.");
  });

  it("нічого не знайдено — текст сервера й «Чекати»", async () => {
    open("/search/abc", () => json(view({ total: 0, checked: 0, message: "Нічого не знайдено." })));
    expect(await screen.findByText("Нічого не знайдено.")).toBeVisible();
    expect(screen.getByRole("button", { name: "Чекати" })).toBeVisible();
  });

  it("пошук старший за добу — текст сервера, дій нема", async () => {
    open("/search/abc", () => json(view({ status: "expired", message: "Пошук застарів, повтори.", groups: READY.groups })));
    expect(await screen.findByText("Пошук застарів, повтори.")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Стрімити" })).not.toBeInTheDocument();
  });

  it("«Закрити» веде на борду", async () => {
    const { router } = open("/search/abc", () => json(READY));
    const user = userEvent.setup();
    await user.click(within(await results()).getByRole("button", { name: "Закрити" }));
    expect(router.state.location.pathname).toBe("/");
  });
});

describe("пошук у мережі: результати", () => {
  it("групи за мовами з заголовками й рядками", async () => {
    open("/search/abc", () => json(READY));
    const dialog = await results();
    expect(within(dialog).getByRole("heading", { name: "Українською" })).toBeVisible();
    expect(within(dialog).getByRole("heading", { name: "Англійською" })).toBeVisible();
    expect(line("4K Dolby Vision · WEB-DL")).toBeVisible();
    expect(line("4K HDR10 · WEB-DL")).toBeVisible();
  });

  it("рядок показує відзнаку, швидкість, потребу, розмір і причину", async () => {
    open("/search/abc", () => json(READY));
    await results();
    const item = within(line("4K Dolby Vision · WEB-DL"));
    expect(item.getByText(STABLE)).toBeVisible();
    expect(item.getByText("Є 150 Мбіт/с · потрібно 17,9 Мбіт/с · 20 ГБ")).toBeVisible();
    expect(item.getByText("стрім")).toBeVisible();
    expect(item.getByRole("button", { name: "Стрімити" })).toBeVisible();
  });

  it("відзнака є в усіх мовах і серед «Інших варіантів»", async () => {
    const stable = row(6, "720p", "WEB-DL", { badge: STABLE });
    open("/search/abc", () => json({ ...READY, others: [stable] }));
    await results();
    expect(screen.getAllByText(STABLE)).toHaveLength(2);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Інші варіанти" }));
    expect(within(line("720p · WEB-DL")).getByText(STABLE)).toBeVisible();
    expect(screen.getAllByText(STABLE)).toHaveLength(3);
  });

  it("запас від 1,3 до 2 — без відзнаки, з попередженням про паузи", async () => {
    open("/search/abc", () => json(READY));
    await results();
    await userEvent.setup().click(screen.getByRole("button", { name: "Інші варіанти" }));
    const item = within(line("1080p · WEB-DL"));
    expect(item.queryByText(STABLE)).not.toBeInTheDocument();
    expect(item.getByText("Можливі паузи: запас швидкості невеликий")).toBeVisible();
  });

  it("швидкість чи потреба невідома — це видно, відзнаки нема", async () => {
    const unknown = row(1, "4K Dolby Vision", "WEB-DL", { mark: "stream", have_mbps: null, need_mbps: null });
    open("/search/abc", () => json(view({ groups: [{ language: "ukr", heading: "Українською", rows: [unknown] }] })));
    await results();
    const item = within(line("4K Dolby Vision · WEB-DL"));
    expect(item.getByText("Є невідомо · потрібно невідомо · 20 ГБ")).toBeVisible();
    expect(item.queryByText(STABLE)).not.toBeInTheDocument();
  });

  it("«Найкраще для скачування» — одна позначка, дія «Скачати»", async () => {
    open("/search/abc", () => json(READY));
    await results();
    expect(screen.getAllByText("Найкраще для скачування")).toHaveLength(1);
    await userEvent.setup().click(screen.getByRole("button", { name: "Інші варіанти" }));
    expect(within(line("1080p · BDRip")).getByRole("button", { name: "Скачати" })).toBeVisible();
  });

  it("«Інші варіанти» спершу згорнуті", async () => {
    open("/search/abc", () => json(READY));
    await results();
    expect(screen.queryByRole("listitem", { name: "720p · WEB-DL" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Інші варіанти" })).toHaveAttribute("aria-expanded", "false");
  });

  it("тайтл уже на телевізорі — підказка й усі роздачі", async () => {
    open("/search/abc", () => json({ ...READY, on_tv: { hint: "Уже на телевізорі" } }));
    await results();
    expect(screen.getByText("Уже на телевізорі")).toBeVisible();
    expect(line("4K Dolby Vision · WEB-DL")).toBeVisible();
    expect(within(line("4K Dolby Vision · WEB-DL")).getByRole("button", { name: "Стрімити" })).toBeEnabled();
  });

  it("роздача, яку вже додано, каже про це й не має кнопки дії", async () => {
    const added = row(1, "4K Dolby Vision", "WEB-DL", { mark: "stream", added: "✅ вже на стрімі" });
    open("/search/abc", () => json(view({ groups: [{ language: "ukr", heading: "Українською", rows: [added] }] })));
    await results();
    const item = within(line("4K Dolby Vision · WEB-DL"));
    expect(item.getByText("✅ вже на стрімі")).toBeVisible();
    expect(item.queryByRole("button", { name: "Стрімити" })).not.toBeInTheDocument();
  });
});

describe("пошук у мережі: дії", () => {
  const post = (calls: Call[]) => calls.filter((c) => c.method === "POST");

  it("«Стрімити» шле дію рядка й показує, що роздачу додають", async () => {
    const { calls } = open("/search/abc", ({ method }) => (method === "POST" ? json({ status: "adding" }, 202) : json(READY)));
    await results();
    await userEvent.setup().click(within(line("4K Dolby Vision · WEB-DL")).getByRole("button", { name: "Стрімити" }));
    expect(post(calls)).toEqual([{ method: "POST", path: "/board/searches/abc/rows/1", body: { action: "stream", confirmed: false } }]);
    expect(await within(line("4K Dolby Vision · WEB-DL")).findByText("Додається…")).toBeVisible();
  });

  it("«Скачати» шле дію download", async () => {
    const { calls } = open("/search/abc", ({ method }) => (method === "POST" ? json({ status: "adding" }, 202) : json(READY)));
    await results();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Інші варіанти" }));
    await user.click(within(line("1080p · BDRip")).getByRole("button", { name: "Скачати" }));
    expect(post(calls)[0]?.body).toEqual({ action: "download", confirmed: false });
  });

  it("сервер каже, що роздача вже додана, — рядок показує позначку, дубля нема", async () => {
    open("/search/abc", ({ method }) => (method === "POST" ? json({ status: "already", added: "✅ вже на стрімі" }) : json(READY)));
    await results();
    await userEvent.setup().click(within(line("4K Dolby Vision · WEB-DL")).getByRole("button", { name: "Стрімити" }));
    expect(await within(line("4K Dolby Vision · WEB-DL")).findByText("✅ вже на стрімі")).toBeVisible();
  });

  it("неперевірена роздача — спершу питання «Стрімити, скачати чи ні?»", async () => {
    const { calls } = open("/search/abc", ({ method }) => (method === "POST" ? json({ status: "adding" }, 202) : json(READY)));
    await results();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Інші варіанти" }));
    await user.click(within(line("720p · WEB-DL")).getByRole("button", { name: "Додати" }));
    expect(post(calls)).toHaveLength(0);
    const question = screen.getByRole("dialog", { name: "Роздача" });
    expect(within(question).getByText("не вдалося перевірити")).toBeVisible();
    expect(within(question).getByText("Стрімити, скачати чи ні?")).toBeVisible();
    await user.click(within(question).getByRole("button", { name: "Скачати" }));
    expect(post(calls)).toEqual([{ method: "POST", path: "/board/searches/abc/rows/5", body: { action: "download", confirmed: true } }]);
  });

  it("відповідь «Ні» на питання нічого не додає", async () => {
    const { calls } = open("/search/abc", () => json(READY));
    await results();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Інші варіанти" }));
    await user.click(within(line("720p · WEB-DL")).getByRole("button", { name: "Додати" }));
    await user.click(within(screen.getByRole("dialog", { name: "Роздача" })).getByRole("button", { name: "Ні" }));
    expect(screen.queryByRole("dialog", { name: "Роздача" })).not.toBeInTheDocument();
    expect(post(calls)).toHaveLength(0);
  });

  it("збій додавання — текст помилки біля рядка", async () => {
    open("/search/abc", ({ method }) => (method === "POST" ? json({ code: "conflict", message: "Пошук застарів, повтори." }, 409) : json(READY)));
    await results();
    await userEvent.setup().click(within(line("4K Dolby Vision · WEB-DL")).getByRole("button", { name: "Стрімити" }));
    expect(await within(line("4K Dolby Vision · WEB-DL")).findByRole("alert")).toHaveTextContent("Пошук застарів, повтори.");
  });
});

describe("пошук у мережі: «Чекати»", () => {
  const work = { tmdb_id: 1, kind: "movie", title: "Дюна: Частина друга", year: 2024, poster: null };

  it("«Чекати» питає, чи це той твір, і «Так» додає в лист очікування", async () => {
    const { calls } = open("/search/abc", ({ method, path }) => {
      if (method === "POST") return json({ status: "added" });
      return path.endsWith("/wait") ? json({ status: "confirm", work, season: null }) : json(READY);
    });
    await results();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Чекати" }));
    const question = await screen.findByRole("dialog", { name: "Чекати" });
    expect(within(question).getByText("Дюна: Частина друга (2024)")).toBeVisible();
    expect(within(question).getByText("Це той фільм?")).toBeVisible();
    await user.click(within(question).getByRole("button", { name: "Так" }));
    expect(await screen.findByText("Додано в лист очікування")).toBeVisible();
    expect(calls.filter((c) => c.method === "POST")).toEqual([
      { method: "POST", path: "/board/searches/abc/wait", body: { tmdb_id: 1, kind: "movie" } },
    ]);
  });

  it("точного збігу нема — вибір із варіантів", async () => {
    const other = { ...work, tmdb_id: 2, title: "Дюна", year: 1984 };
    const { calls } = open("/search/abc", ({ method, path }) => {
      if (method === "POST") return json({ status: "added" });
      return path.endsWith("/wait") ? json({ status: "choose", options: [work, other] }) : json(READY);
    });
    await results();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Чекати" }));
    const question = await screen.findByRole("dialog", { name: "Чекати" });
    await user.click(within(question).getByRole("button", { name: "Дюна (1984)" }));
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ tmdb_id: 2, kind: "movie" });
  });

  it("твір уже в листі — це сказано", async () => {
    open("/search/abc", ({ method, path }) => {
      if (method === "POST") return json({ status: "already" });
      return path.endsWith("/wait") ? json({ status: "confirm", work, season: 2 }) : json(READY);
    });
    await results();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Чекати" }));
    const question = await screen.findByRole("dialog", { name: "Чекати" });
    expect(within(question).getByText("Чекаємо сезон 2")).toBeVisible();
    await user.click(within(question).getByRole("button", { name: "Так" }));
    expect(await screen.findByText("Цей твір уже в листі очікування")).toBeVisible();
  });

  it("каталог не відповідає — текст сервера, нічого не додано", async () => {
    open("/search/abc", ({ path }) =>
      path.endsWith("/wait") ? json({ status: "catalog_down", message: "Каталог не відповідає — у лист не додано. Спробуй пізніше." }) : json(READY),
    );
    await results();
    await userEvent.setup().click(screen.getByRole("button", { name: "Чекати" }));
    expect(await screen.findByText("Каталог не відповідає — у лист не додано. Спробуй пізніше.")).toBeVisible();
  });
});
