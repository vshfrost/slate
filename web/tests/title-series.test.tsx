import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { board, cardOf, full, json, openAt, requests, type Release, type TitleCard } from "./support/title";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const state = (patch: Partial<NonNullable<Release["series"]>> = {}) => ({ season: 1, have: 5, total: 10, new: 0, stale: false, ...patch });
const open = async (card: TitleCard) => {
  openAt(`/title/${card.id}`, board(card));
  await screen.findByRole("heading", { level: 1, name: card.title });
};
const path = (input: string | URL | Request) => (typeof input === "string" ? input : input instanceof URL ? input.pathname : input.url);
const posts = () => vi.mocked(fetch).mock.calls.filter(([, init]) => init?.method === "POST").map(([input]) => path(input));

describe("картка серіалу: ще виходить", () => {
  it("серіал триває → у стані «Ще виходить»", async () => {
    await open(cardOf({ running: true }));
    expect(within(screen.getByRole("group", { name: "Стан" })).getByText("Ще виходить")).toBeInTheDocument();
  });

  it("завершений чи невідомо → без позначки", async () => {
    await open(cardOf({ running: false }));
    expect(screen.queryByText("Ще виходить")).not.toBeInTheDocument();
  });

  it("на стіні позначки «ще виходить» нема", async () => {
    openAt("/", board(cardOf({ running: true })));
    await screen.findByRole("link", { name: /Дюна/ });
    expect(screen.queryByText("Ще виходить")).not.toBeInTheDocument();
  });
});

describe("картка серіалу: стан сезону", () => {
  it("неповний серіал → «5 з 10»", async () => {
    await open(cardOf({ releases: [full({ series: state() })] }));
    expect(screen.getByText("5 з 10")).toBeInTheDocument();
  });

  it("нові серії позначені числом", async () => {
    await open(cardOf({ releases: [full({ series: state({ new: 2 }) })] }));
    expect(screen.getByText("Нових серій: 2")).toBeInTheDocument();
  });

  it("роздача, що не оновлюється, позначена", async () => {
    await open(cardOf({ releases: [full({ series: state({ stale: true }) })] }));
    expect(screen.getByText("Роздача не оновлюється")).toBeInTheDocument();
  });

  it("без нових серій і зі свіжою роздачею — лише «5 з 10»", async () => {
    await open(cardOf({ releases: [full({ series: state() })] }));
    expect(screen.queryByText(/Нових серій/)).not.toBeInTheDocument();
    expect(screen.queryByText("Роздача не оновлюється")).not.toBeInTheDocument();
  });

  it("роздача без стеження → стану серіалу й кнопки нема", async () => {
    await open(cardOf());
    expect(screen.queryByText(/ з /)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Перестати стежити" })).not.toBeInTheDocument();
  });

  it("кілька сезонів → стан показано для вибраного", async () => {
    await open(
      cardOf({
        releases: [
          full({ id: "n", name: "Рік S02", hash: "n2", series: state({ season: 2, have: 3, total: 8 }) }),
          full({ id: "o", name: "Рік S01", hash: "o1", series: state({ season: 1, have: 10, total: 10 }) }),
        ],
      }),
    );
    expect(screen.getByText("3 з 8")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Рік S01" }));
    expect(screen.getByText("10 з 10")).toBeInTheDocument();
    expect(screen.queryByText("3 з 8")).not.toBeInTheDocument();
  });
});

describe("картка серіалу: «Перестати стежити»", () => {
  const watched = () => cardOf({ releases: [full({ hash: "aa11", series: state() })] });

  it("натискання лише питає, нічого не змінює", async () => {
    await open(watched());
    await userEvent.click(screen.getByRole("button", { name: "Перестати стежити" }));
    const dialog = await screen.findByRole("dialog", { name: "Перестати стежити?" });
    expect(within(dialog).getByText(/Торент лишиться/)).toBeInTheDocument();
    expect(posts()).toEqual([]);
  });

  it("«Скасувати» закриває вікно без запиту", async () => {
    await open(watched());
    await userEvent.click(screen.getByRole("button", { name: "Перестати стежити" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Скасувати" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(posts()).toEqual([]);
    expect(screen.getByText("5 з 10")).toBeInTheDocument();
  });

  it("підтвердження знімає стеження, і стан серіалу зникає", async () => {
    let card = watched();
    openAt(`/title/${card.id}`, (url) => {
      if (url.pathname === "/board/releases/aa11/unwatch") {
        card = cardOf({ releases: [full({ hash: "aa11", series: null })] });
        return new Response(null, { status: 204 });
      }
      return board(card)(url);
    });
    await screen.findByRole("heading", { level: 1, name: "Дюна" });
    await userEvent.click(screen.getByRole("button", { name: "Перестати стежити" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Перестати стежити" }));
    await waitFor(() => { expect(screen.queryByText("5 з 10")).not.toBeInTheDocument(); });
    expect(posts()).toEqual(["/board/releases/aa11/unwatch"]);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(requests.some((u) => u.pathname === "/board/titles/t1")).toBe(true);
  });

  it("вибрану роздачу прибрали, поки питання відкрите → вікно зникає, інший сезон не знімається", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const other = full({ id: "n", name: "Рік S02", hash: "n2", series: state({ season: 2, have: 3, total: 8 }) });
    let card = cardOf({ releases: [other, full({ id: "o", name: "Рік S01", hash: "o1", series: state() })] });
    openAt(`/title/${card.id}`, (url) => board(card)(url));
    await screen.findByRole("heading", { level: 1, name: "Дюна" });
    await userEvent.click(screen.getByRole("button", { name: "Рік S01" }));
    await userEvent.click(screen.getByRole("button", { name: "Перестати стежити" }));
    expect(await screen.findByRole("dialog", { name: "Перестати стежити?" })).toBeInTheDocument();
    // Борда сама перечитує картку: вибраної роздачі вже нема, на її місці інший сезон.
    card = cardOf({ releases: [other] });
    await act(() => vi.advanceTimersByTimeAsync(5000));
    expect(screen.getByText("3 з 8")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(posts()).toEqual([]);
  });

  it("збій сервера → сказано, стан лишається", async () => {
    const card = watched();
    openAt(`/title/${card.id}`, (url) =>
      url.pathname === "/board/releases/aa11/unwatch" ? json({ code: "unavailable", message: "Не вдалося" }, 503) : board(card)(url),
    );
    await screen.findByRole("heading", { level: 1, name: "Дюна" });
    await userEvent.click(screen.getByRole("button", { name: "Перестати стежити" }));
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Перестати стежити" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Не вдалося");
    expect(screen.getByText("5 з 10")).toBeInTheDocument();
  });
});

describe("картка: переглянуте", () => {
  it("додивлений фільм → дата", async () => {
    await open(cardOf({ watched: true, last_played: { at: "2026-03-02T12:00:00Z", season: null, episode: null } }));
    expect(screen.getByText("Переглянуто 02.03.2026")).toBeInTheDocument();
  });

  it("додивлений серіал → дата, сезон і остання серія", async () => {
    await open(cardOf({ watched: true, last_played: { at: "2026-03-02T12:00:00Z", season: 1, episode: 4 } }));
    expect(screen.getByText("Переглянуто 02.03.2026 · сезон 1, серія 4")).toBeInTheDocument();
  });

  it("нічого не переглянуто → рядка нема", async () => {
    await open(cardOf());
    expect(screen.queryByText(/^Переглянуто /)).not.toBeInTheDocument();
  });
});
