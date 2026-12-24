import { act, render, screen, within } from "@testing-library/react";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { routes } from "../src/routes";
import { board, cardOf, full, json, openAt, requests, type Release, type Responder, type TitleCard } from "./support/title";

const POLL = 5000;

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const downloading = (percent: number, patch: Partial<NonNullable<Release["download"]>> = {}): Release =>
  full({ download: { percent, speed: 4_800_000, eta: 600, remux: null, ...patch } });

const later = async (ms = POLL) => {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
};

// Відповідач, чия картка береться з поточного значення `current`.
const live = (current: () => TitleCard): Responder => (url) => board(current())(url);

describe("стіна: живий відсоток", () => {
  const wallWith = (percent: number): Responder => () =>
    json({
      items: [{ id: "t1", title: "Дюна", year: 2021, poster: null, available: false, downloading: percent, watched: false }],
      total: 1,
      unavailable: [],
    });

  it("відсоток на значку оновлюється сам, без перезавантаження сторінки", async () => {
    let percent = 10;
    vi.stubGlobal("fetch", vi.fn((input: string | URL | Request) => {
      const raw = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      return Promise.resolve(wallWith(percent)(new URL(raw, "http://slate.test")));
    }));
    render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/"] })} />);
    expect(await screen.findByRole("img", { name: "Скачується, 10%" })).toBeInTheDocument();
    percent = 35;
    await later();
    expect(await screen.findByRole("img", { name: "Скачується, 35%" })).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Скачується, 10%" })).not.toBeInTheDocument();
  });

  it("значок «доступно» з'являється, коли скачування закінчилось", async () => {
    let done = false;
    vi.stubGlobal("fetch", vi.fn(() =>
      Promise.resolve(json({
        items: [{ id: "t1", title: "Дюна", year: 2021, poster: null, available: done, downloading: done ? null : 99, watched: false }],
        total: 1,
        unavailable: [],
      })),
    ));
    render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/"] })} />);
    await screen.findByRole("img", { name: "Скачується, 99%" });
    done = true;
    await later();
    expect(await screen.findByRole("img", { name: "Доступно" })).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: /Скачується/ })).not.toBeInTheDocument();
  });
});

describe("картка: прогрес скачування", () => {
  const openCard = async (card: TitleCard) => {
    openAt(`/title/${card.id}`, board(card));
    await screen.findByRole("heading", { level: 1, name: card.title });
  };
  const block = () => screen.getByRole("group", { name: "Скачування" });

  it("відсоток, швидкість, час до кінця й стан ремуксу", async () => {
    await openCard(cardOf({ downloading: 40, releases: [downloading(40)] }));
    expect(within(block()).getByRole("progressbar", { name: "Скачування" })).toHaveAttribute("aria-valuenow", "40");
    expect(within(block()).getByText("40%")).toBeInTheDocument();
    expect(within(block()).getByText("Швидкість: 4,8 МБ/с")).toBeInTheDocument();
    expect(within(block()).getByText("Лишилось: 10 хв")).toBeInTheDocument();
    expect(within(block()).getByText("Ремукс: ще не почався")).toBeInTheDocument();
  });

  it("час до кінця невідомий → «невідомо»", async () => {
    await openCard(cardOf({ releases: [downloading(10, { eta: null, speed: 0 })] }));
    expect(within(block()).getByText("Лишилось: невідомо")).toBeInTheDocument();
  });

  it("скачано → 100% і стан ремуксу, без швидкості й часу", async () => {
    await openCard(cardOf({ releases: [downloading(100, { speed: 0, eta: 0, remux: "remuxing" })] }));
    expect(within(block()).getByText("100%")).toBeInTheDocument();
    expect(within(block()).getByText("Ремукс: триває")).toBeInTheDocument();
    expect(within(block()).queryByText(/Швидкість/)).not.toBeInTheDocument();
    expect(within(block()).queryByText(/Лишилось/)).not.toBeInTheDocument();
  });

  it("роздача не качається → блоку скачування нема", async () => {
    await openCard(cardOf());
    expect(screen.queryByRole("group", { name: "Скачування" })).not.toBeInTheDocument();
  });

  it("дані оновлюються самі: новий відсоток, швидкість і ремукс без перезавантаження", async () => {
    let card = cardOf({ downloading: 40, releases: [downloading(40)] });
    openAt(`/title/${card.id}`, live(() => card));
    await screen.findByRole("heading", { level: 1, name: "Дюна" });
    expect(within(block()).getByText("40%")).toBeInTheDocument();
    card = cardOf({ downloading: null, releases: [downloading(100, { speed: 0, eta: 0, remux: "analyzing" })] });
    const before = requests.length;
    await later();
    expect(await within(block()).findByText("100%")).toBeInTheDocument();
    expect(within(block()).getByText("Ремукс: аналіз")).toBeInTheDocument();
    expect(requests.length).toBeGreaterThan(before);
  });

  it("оновлення не скидає вибрану роздачу", async () => {
    const two = () => cardOf({ releases: [downloading(40), full({ id: "o", name: "Рік S01", hash: "o1" })] });
    let card = two();
    openAt(`/title/${card.id}`, live(() => card));
    await screen.findByRole("heading", { level: 1, name: "Дюна" });
    const group = screen.getByRole("group", { name: "Роздача" });
    const other = within(group).getByRole("button", { name: "Рік S01" });
    other.click();
    await later(0);
    card = two();
    const before = requests.length;
    await later();
    expect(requests.length).toBeGreaterThan(before);
    expect(within(screen.getByRole("group", { name: "Роздача" })).getByRole("button", { name: "Рік S01" })).toHaveAttribute("aria-pressed", "true");
  });
});
