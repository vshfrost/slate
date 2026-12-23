import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { board, cardOf, json, openAt, requests, type TitleCard } from "./support/title";

afterEach(() => {
  vi.unstubAllGlobals();
});

type Put = { text: string; revision: number };
type Answer = { status: number; note?: { text: string; revision: number } };

// Борда з нотаткою: `puts` — що надіслано, `answers` — відповіді на збереження по черзі, `fresh` — що віддасть читання нотатки.
async function open(card: TitleCard, { answers = [], fresh }: { answers?: Answer[]; fresh?: { text: string; revision: number } } = {}) {
  const puts: Put[] = [];
  const queue = [...answers];
  const base = board(card);
  openAt(`/title/${card.id}`, (url, init) => {
    const path = `/board/titles/${card.id}/note`;
    if (url.pathname !== path) return base(url);
    if (init?.method === "PUT") {
      const sent = JSON.parse(init.body as string) as Put;
      puts.push(sent);
      const answer = queue.shift() ?? { status: 200, note: { text: sent.text, revision: sent.revision + 1 } };
      return answer.status === 200 ? json(answer.note) : json({ code: "x", message: "x", field_errors: [] }, answer.status);
    }
    return json(fresh ?? card.note);
  });
  await screen.findByRole("heading", { level: 1, name: card.title });
  return { puts };
}

const field = () => screen.getByRole("textbox", { name: "Спільна нотатка" });
const type = async (text: string) => {
  await userEvent.clear(field());
  if (text !== "") await userEvent.type(field(), text);
};

describe("картка: вкладка «Нотатка»", () => {
  it("вкладка «Нотатка» відкрита першою", async () => {
    await open(cardOf());
    expect(screen.getByRole("tab", { name: "Нотатка" })).toHaveAttribute("aria-selected", "true");
  });

  it("є нотатка → її текст у полі", async () => {
    await open(cardOf({ note: { text: "Подивимося разом у суботу.", revision: 3 } }));
    expect(field()).toHaveValue("Подивимося разом у суботу.");
  });

  it("нотатки нема → поле порожнє, «Зберегти» і «Стерти» неактивні", async () => {
    await open(cardOf());
    expect(field()).toHaveValue("");
    expect(screen.getByRole("button", { name: "Зберегти" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Стерти" })).toBeDisabled();
  });

  it("змінений текст → «Зберегти» надсилає текст і ревізію, що були в картці", async () => {
    const { puts } = await open(cardOf({ note: { text: "стара", revision: 3 } }));
    await type("нова");
    await userEvent.click(screen.getByRole("button", { name: "Зберегти" }));
    expect(await screen.findByText("Спільну нотатку збережено")).toBeInTheDocument();
    expect(puts).toEqual([{ text: "нова", revision: 3 }]);
    expect(field()).toHaveValue("нова");
  });

  it("друге збереження йде з ревізією з відповіді першого", async () => {
    const { puts } = await open(cardOf());
    await type("перша");
    await userEvent.click(screen.getByRole("button", { name: "Зберегти" }));
    await screen.findByText("Спільну нотатку збережено");
    await type("друга");
    await userEvent.click(screen.getByRole("button", { name: "Зберегти" }));
    await waitFor(() => { expect(puts).toHaveLength(2); });
    expect(puts.map((p) => p.revision)).toEqual([0, 1]);
  });

  it("текст не змінено → «Зберегти» неактивна", async () => {
    await open(cardOf({ note: { text: "стара", revision: 1 } }));
    expect(screen.getByRole("button", { name: "Зберегти" })).toBeDisabled();
  });

  it("збій збереження → повідомлення, текст у полі лишається", async () => {
    await open(cardOf(), { answers: [{ status: 500 }] });
    await type("моя");
    await userEvent.click(screen.getByRole("button", { name: "Зберегти" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Не вдалося зберегти нотатку");
    expect(field()).toHaveValue("моя");
  });
});

describe("картка: стирання нотатки", () => {
  const withNote = () => cardOf({ note: { text: "перша", revision: 2 } });

  it("«Стерти» питає підтвердження й нічого не шле до нього", async () => {
    const { puts } = await open(withNote());
    await userEvent.click(screen.getByRole("button", { name: "Стерти" }));
    const dialog = await screen.findByRole("dialog", { name: "Стерти спільну нотатку?" });
    expect(dialog).toBeInTheDocument();
    expect(puts).toEqual([]);
  });

  it("підтвердження стирає: порожній текст з ревізією картки", async () => {
    const { puts } = await open(withNote());
    await userEvent.click(screen.getByRole("button", { name: "Стерти" }));
    const dialog = await screen.findByRole("dialog", { name: "Стерти спільну нотатку?" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Стерти" }));
    expect(await screen.findByText("Нотатку стерто")).toBeInTheDocument();
    expect(puts).toEqual([{ text: "", revision: 2 }]);
    expect(field()).toHaveValue("");
  });

  it("скасування лишає нотатку й нічого не шле", async () => {
    const { puts } = await open(withNote());
    await userEvent.click(screen.getByRole("button", { name: "Стерти" }));
    const dialog = await screen.findByRole("dialog", { name: "Стерти спільну нотатку?" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Скасувати" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(puts).toEqual([]);
    expect(field()).toHaveValue("перша");
  });
});

describe("картка: конфлікт нотатки", () => {
  const stale = () => cardOf({ note: { text: "початок", revision: 1 } });
  const theirs = { text: "Залишити на неділю", revision: 2 };

  const conflict = async () => {
    const { puts } = await open(stale(), { answers: [{ status: 409 }], fresh: theirs });
    await type("мій текст");
    await userEvent.click(screen.getByRole("button", { name: "Зберегти" }));
    const dialog = await screen.findByRole("dialog", { name: "Нотатка вже змінилася" });
    return { puts, dialog };
  };

  it("409 → вікно показує обидва тексти, нотатка не перезаписана", async () => {
    const { dialog, puts } = await conflict();
    expect(dialog).toHaveTextContent("Новий текст — «Залишити на неділю»");
    expect(dialog).toHaveTextContent("Ваш текст — «мій текст»");
    expect(puts).toHaveLength(1);
    expect(requests.some((url) => url.pathname === "/board/titles/t1/note")).toBe(true);
  });

  it("«Зберегти мій» перезаписує з ревізією, яку людина щойно побачила", async () => {
    const { dialog, puts } = await conflict();
    await userEvent.click(within(dialog).getByRole("button", { name: "Зберегти мій" }));
    expect(await screen.findByText("Спільну нотатку збережено")).toBeInTheDocument();
    expect(puts).toEqual([
      { text: "мій текст", revision: 1 },
      { text: "мій текст", revision: 2 },
    ]);
    expect(field()).toHaveValue("мій текст");
  });

  it("«Лишити новий» не перезаписує: у полі чужий текст", async () => {
    const { dialog, puts } = await conflict();
    await userEvent.click(within(dialog).getByRole("button", { name: "Лишити новий" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(puts).toHaveLength(1);
    expect(field()).toHaveValue("Залишити на неділю");
  });
});
