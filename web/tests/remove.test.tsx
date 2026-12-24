import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { routes } from "../src/routes";
import { board, cardOf, full, json, type Release, type TitleCard } from "./support/title";

const POLL = 5000;

type Call = { path: string; body: unknown };
let calls: Call[] = [];
let card: TitleCard;
// Відповідь на POST прибирання; тест міняє її, щоб показати 404 чи збій.
let reply: () => Response;

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  calls = [];
  reply = () => json({ status: "queued" }, 202);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const open = async (initial: TitleCard) => {
  card = initial;
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string | URL | Request, init?: RequestInit) => {
      const raw = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const url = new URL(raw, "http://slate.test");
      if (init?.method === "POST") {
        calls.push({ path: url.pathname, body: JSON.parse(init.body as string) as unknown });
        return Promise.resolve(reply());
      }
      return Promise.resolve(board(card)(url));
    }),
  );
  render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: [`/title/${initial.id}`] })} />);
  await screen.findByRole("heading", { level: 1, name: initial.title });
};
const later = async (ms = POLL) => {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
};
const click = async (name: string | RegExp) => {
  await userEvent.click(screen.getByRole("button", { name }));
};
const dialog = () => screen.getByRole("dialog");

const streaming = (patch: Partial<Release> = {}): Release => full({ streaming: true, ...patch });
const downloaded = (patch: Partial<Release> = {}): Release =>
  full({ download: { percent: 100, speed: 0, eta: 0, remux: "clean" }, ...patch });

describe("прибрати стрім", () => {
  it("стрім → «Прибрати», а кнопок скачаного нема", async () => {
    await open(cardOf({ releases: [streaming()] }));
    expect(screen.getByRole("button", { name: "Прибрати" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Видалити з файлами" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Лише торент" })).not.toBeInTheDocument();
  });

  it("без підтвердження нічого не йде: питання, «Ні» його закриває", async () => {
    await open(cardOf({ releases: [streaming()] }));
    await click("Прибрати");
    expect(within(dialog()).getByText(/Прибрати стрім/)).toBeInTheDocument();
    expect(calls).toEqual([]);
    await userEvent.click(within(dialog()).getByRole("button", { name: "Ні" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it("«Так» шле запит прибрати стрім цієї роздачі за hash", async () => {
    await open(cardOf({ releases: [streaming({ hash: "aa11" })] }));
    await click("Прибрати");
    await userEvent.click(within(dialog()).getByRole("button", { name: "Так" }));
    expect(calls).toEqual([{ path: "/board/releases/aa11/remove", body: { mode: "stream" } }]);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("роздача, якої ні стрімлять, ні качають → кнопок прибирання нема", async () => {
    await open(cardOf({ releases: [full()] }));
    expect(screen.queryByRole("button", { name: "Прибрати" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Лише торент" })).not.toBeInTheDocument();
  });
});

describe("прибрати скачане", () => {
  it("скачане → «Видалити з файлами» і «Лише торент»", async () => {
    await open(cardOf({ releases: [downloaded()] }));
    expect(screen.getByRole("button", { name: "Видалити з файлами" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Лише торент" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Прибрати" })).not.toBeInTheDocument();
  });

  it("«Видалити з файлами» → підтвердження називає наслідок, «Так» шле mode=files", async () => {
    await open(cardOf({ releases: [downloaded({ hash: "bb22" })] }));
    await click("Видалити з файлами");
    expect(within(dialog()).getByText(/разом з файлами/)).toBeInTheDocument();
    expect(calls).toEqual([]);
    await userEvent.click(within(dialog()).getByRole("button", { name: "Так" }));
    expect(calls).toEqual([{ path: "/board/releases/bb22/remove", body: { mode: "files" } }]);
  });

  it("«Лише торент» → попередження, що файли лишаться в Jellyfin; «Так» шле mode=torrent", async () => {
    await open(cardOf({ releases: [downloaded({ hash: "bb22" })] }));
    await click("Лише торент");
    expect(within(dialog()).getByText(/Файли лишаться в Jellyfin/)).toBeInTheDocument();
    await userEvent.click(within(dialog()).getByRole("button", { name: "Так" }));
    expect(calls).toEqual([{ path: "/board/releases/bb22/remove", body: { mode: "torrent" } }]);
  });

  it("стрім і скачування однієї роздачі → обидва набори кнопок", async () => {
    await open(cardOf({ releases: [downloaded({ streaming: true })] }));
    expect(screen.getByRole("button", { name: "Прибрати" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Видалити з файлами" })).toBeInTheDocument();
  });

  it("торент прибрано, файли лишились → картка каже про це", async () => {
    await open(cardOf({ available: true, releases: [full({ kept: true })] }));
    expect(screen.getByText(/Файли лишились у Jellyfin/)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Доступно" })).toBeInTheDocument();
  });
});

describe("яка саме роздача", () => {
  const two = (): TitleCard =>
    cardOf({
      releases: [
        streaming({ id: "n", name: "Рік S02", hash: "n2" }),
        streaming({ id: "o", name: "Рік S01", hash: "o1" }),
      ],
    });

  it("прибирається вибрана в перемикачі, а не перша", async () => {
    await open(two());
    await userEvent.click(within(screen.getByRole("group", { name: "Роздача" })).getByRole("button", { name: "Рік S01" }));
    await click("Прибрати");
    await userEvent.click(within(dialog()).getByRole("button", { name: "Так" }));
    expect(calls).toEqual([{ path: "/board/releases/o1/remove", body: { mode: "stream" } }]);
  });

  it("список змінився до натискання → прибирається вибрана, не сусідня", async () => {
    await open(two());
    await userEvent.click(within(screen.getByRole("group", { name: "Роздача" })).getByRole("button", { name: "Рік S01" }));
    // Поки людина дивилась, додали нову роздачу й вона стала першою: «Рік S01» зсунулась.
    card = cardOf({
      releases: [streaming({ id: "z", name: "Рік S03", hash: "z3" }), ...two().releases],
    });
    await later();
    const group = screen.getByRole("group", { name: "Роздача" });
    expect(within(group).getByRole("button", { name: "Рік S01" })).toHaveAttribute("aria-pressed", "true");
    await click("Прибрати");
    await userEvent.click(within(dialog()).getByRole("button", { name: "Так" }));
    expect(calls).toEqual([{ path: "/board/releases/o1/remove", body: { mode: "stream" } }]);
  });

  it("вибрану роздачу вже прибрали → ніщо не вибрано мовчки, а перша не прибирається", async () => {
    await open(two());
    await userEvent.click(within(screen.getByRole("group", { name: "Роздача" })).getByRole("button", { name: "Рік S01" }));
    await click("Прибрати");
    // Питання відкрите, а роздачу прибрали десь ще (Telegram).
    card = cardOf({ releases: [streaming({ id: "n", name: "Рік S02", hash: "n2" })] });
    await later();
    await userEvent.click(within(dialog()).getByRole("button", { name: "Так" }));
    expect(calls.map((c) => c.path)).not.toContain("/board/releases/n2/remove");
  });
});

describe("після прибирання", () => {
  it("картка оновлюється: стрім прибрано → «Доступно» зникає, тайтл лишається", async () => {
    await open(cardOf({ available: true, releases: [streaming()] }));
    await click("Прибрати");
    card = cardOf({ available: false, releases: [full()] });
    await userEvent.click(within(dialog()).getByRole("button", { name: "Так" }));
    await later(0);
    expect(await screen.findByText("Поки не на телевізорі")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Дюна" })).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Доступно" })).not.toBeInTheDocument();
  });

  it("Прибирання йде в черзі → картка каже «Прибираємо…»", async () => {
    await open(cardOf({ releases: [streaming()] }));
    await click("Прибрати");
    await userEvent.click(within(dialog()).getByRole("button", { name: "Так" }));
    expect(await screen.findByText("Прибираємо…")).toBeInTheDocument();
  });

  it("роздачі вже нема (404) → повідомлення, картка оновлюється", async () => {
    await open(cardOf({ releases: [streaming()] }));
    await click("Прибрати");
    reply = () => json({ detail: "gone" }, 404);
    card = cardOf({ releases: [full()] });
    await userEvent.click(within(dialog()).getByRole("button", { name: "Так" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Роздачі вже нема");
    await later(0);
    expect(screen.queryByRole("button", { name: "Прибрати" })).not.toBeInTheDocument();
  });

  it("збій сервера → повідомлення, кнопка лишається для повтору", async () => {
    await open(cardOf({ releases: [streaming()] }));
    await click("Прибрати");
    reply = () => json({ detail: "boom" }, 500);
    await userEvent.click(within(dialog()).getByRole("button", { name: "Так" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Не вдалося прибрати");
    expect(screen.getByRole("button", { name: "Прибрати" })).toBeInTheDocument();
  });
});
