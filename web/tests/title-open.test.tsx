import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import css from "../src/styles.css?raw";
import { board, cardOf, openAt, requests } from "./support/title";

type Step = { named: string[]; done?: string[] };
const named = () => [...document.querySelectorAll('[data-vt="poster"]')].map((node) => node.tagName + ":" + (node.getAttribute("src") ?? ""));

// Підміна View Transitions: пише, що було названо в мить виклику й після оновлення.
function stubTransitions() {
  const calls: Step[] = [];
  const finish: (() => void)[] = [];
  const start = vi.fn((update: () => void | Promise<void>) => {
    const step: Step = { named: named() };
    calls.push(step);
    const updated = Promise.resolve(update());
    void updated.then(() => { step.done = named(); });
    return { updateCallbackDone: updated, ready: updated, finished: new Promise<void>((resolve) => { finish.push(resolve); }), skipTransition: vi.fn() };
  });
  vi.stubGlobal("document", Object.assign(document, { startViewTransition: start }));
  return { start, calls, finish };
}

const reduceMotion = (reduce: boolean) => {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: reduce && query.includes("prefers-reduced-motion"),
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    onchange: null,
    dispatchEvent: () => false,
  }));
};

afterEach(() => {
  vi.unstubAllGlobals();
  Reflect.deleteProperty(document, "startViewTransition");
});

const wallLink = () => screen.findByRole("link", { name: /Дюна/ });
const cardHeading = () => screen.findByRole("heading", { level: 1, name: "Дюна" });

describe("відкриття: без переходу", () => {
  it("браузер не вміє View Transitions → картка відкривається одразу", async () => {
    reduceMotion(false);
    openAt("/", board(cardOf()));
    await userEvent.click(await wallLink());
    expect(await cardHeading()).toBeInTheDocument();
  });

  it("зменшення руху → перехід не запускається, картка відкривається одразу", async () => {
    reduceMotion(true);
    const { start } = stubTransitions();
    openAt("/", board(cardOf()));
    await userEvent.click(await wallLink());
    expect(await cardHeading()).toBeInTheDocument();
    expect(start).not.toHaveBeenCalled();
  });

  it("/title/<id> напряму → та сама картка, стіна не вантажиться", async () => {
    reduceMotion(false);
    const { start } = stubTransitions();
    openAt("/title/t1", board(cardOf()));
    expect(await cardHeading()).toBeInTheDocument();
    expect(screen.getByText("UA, EN")).toBeInTheDocument();
    expect(start).not.toHaveBeenCalled();
    expect(requests.map((url) => url.pathname)).not.toContain("/board/titles");
  });
});

describe("відкриття: постер розгортається в картку", () => {
  it("у мить, коли оновлення завершилось (новий знімок), у картці вже є постер, а не «Завантаження…»", async () => {
    reduceMotion(false);
    const { calls } = stubTransitions();
    const slow = async (url: URL) => {
      if (url.pathname.startsWith("/board/titles/")) await new Promise((resolve) => setTimeout(resolve, 100));
      return board(cardOf())(url);
    };
    openAt("/", slow);
    await userEvent.click(await wallLink());
    expect(await cardHeading()).toBeInTheDocument();
    expect(calls[0]?.done).toEqual(["IMG:/works/t1/poster"]);
  });

  it("клік по постеру запускає перехід: у мить старту названо лише постер стіни, після — лише постер картки", async () => {
    reduceMotion(false);
    const { start, calls } = stubTransitions();
    openAt("/", board(cardOf()));
    await userEvent.click(await wallLink());
    expect(await cardHeading()).toBeInTheDocument();
    expect(start).toHaveBeenCalledTimes(1);
    expect(calls[0]?.named).toEqual(["IMG:/works/t1/poster?size=small"]);
    expect(named()).toEqual(["IMG:/works/t1/poster"]);
  });

  it("тайтл без постера теж відкривається з переходом: назва є на заглушці", async () => {
    reduceMotion(false);
    const { start, calls } = stubTransitions();
    openAt("/", board(cardOf({ poster: null })));
    await userEvent.click(await wallLink());
    expect(await screen.findByRole("heading", { level: 1, name: "Дюна" })).toBeInTheDocument();
    expect(start).toHaveBeenCalledTimes(1);
    expect(calls[0]?.named).toHaveLength(1);
  });

  it("перехід 650 мс і cubic-bezier(.19,.85,.22,1) у styles.css", () => {
    const group = /::view-transition-group\(title-poster\)\s*\{([^}]*)\}/.exec(css);
    expect(group).not.toBeNull();
    expect(group?.[1]).toMatch(/animation-duration:\s*650ms/);
    expect(group?.[1]).toMatch(/animation-timing-function:\s*cubic-bezier\(\s*0?\.19,\s*0?\.85,\s*0?\.22,\s*1\s*\)/);
    expect(css).toMatch(/\[data-vt="poster"\]\s*\{[^}]*view-transition-name:\s*title-poster/);
  });
});

describe("повернення: назад до стіни", () => {
  const openCard = async () => {
    reduceMotion(false);
    const transitions = stubTransitions();
    openAt("/", board(cardOf()));
    const link = await wallLink();
    await userEvent.click(link);
    await cardHeading();
    return { ...transitions, link };
  };

  it("«Закрити» запускає перехід назад: у мить старту названо лише постер картки, після — постер стіни", async () => {
    const { start, calls } = await openCard();
    await userEvent.click(screen.getByRole("button", { name: "Закрити" }));
    await waitFor(() => { expect(screen.queryByRole("heading", { level: 1, name: "Дюна" })).not.toBeInTheDocument(); });
    expect(start).toHaveBeenCalledTimes(2);
    expect(calls[1]?.named).toEqual(["IMG:/works/t1/poster"]);
    expect(named()).toEqual(["IMG:/works/t1/poster?size=small"]);
  });

  it("назва зі стіни знімається, коли перехід закінчився", async () => {
    const { finish } = await openCard();
    await userEvent.click(screen.getByRole("button", { name: "Закрити" }));
    await waitFor(() => { expect(named()).toHaveLength(1); });
    await act(async () => { finish.forEach((done) => { done(); }); await Promise.resolve(); });
    expect(named()).toEqual([]);
  });

  it("Escape теж закриває картку", async () => {
    await openCard();
    await userEvent.keyboard("{Escape}");
    await waitFor(() => { expect(screen.queryByRole("heading", { level: 1, name: "Дюна" })).not.toBeInTheDocument(); });
    expect(await wallLink()).toBeInTheDocument();
  });

  it("стіна не вантажиться знову, а фокус повертається на постер", async () => {
    const { link } = await openCard();
    await userEvent.click(screen.getByRole("button", { name: "Закрити" }));
    await waitFor(() => { expect(screen.queryByRole("heading", { level: 1, name: "Дюна" })).not.toBeInTheDocument(); });
    expect(await wallLink()).toBe(link);
    expect(link).toHaveFocus();
    expect(requests.filter((url) => url.pathname === "/board/titles")).toHaveLength(1);
  });

  it("поки картка відкрита, стіна позаду схована від читача екрана", async () => {
    await openCard();
    expect(screen.queryByRole("link", { name: /Дюна/ })).not.toBeInTheDocument();
  });

  it("картка відкрита напряму: «Закрити» веде на стіну без переходу, якщо браузер його не вміє", async () => {
    reduceMotion(false);
    openAt("/title/t1", board(cardOf()));
    await cardHeading();
    await userEvent.click(screen.getByRole("button", { name: "Закрити" }));
    expect(await wallLink()).toBeInTheDocument();
  });

  it("зменшення руху → повернення без переходу", async () => {
    const { start } = await openCard();
    reduceMotion(true);
    await userEvent.click(screen.getByRole("button", { name: "Закрити" }));
    expect(await wallLink()).toBeInTheDocument();
    expect(start).toHaveBeenCalledTimes(1);
  });
});
