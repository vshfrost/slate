import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { board, cardOf, full, JELLYFIN, json, openAt, ready, requests, type Play, type TitleCard } from "./support/title";

afterEach(() => {
  vi.unstubAllGlobals();
});

const open = async (card: TitleCard, play?: Parameters<typeof board>[1]) => {
  openAt(`/title/${card.id}`, board(card, play));
  await screen.findByRole("heading", { level: 1, name: card.title });
};
const playLink = async (): Promise<HTMLElement> => screen.findByRole("link", { name: "Відтворити" });
const asked = () => requests.filter((url) => url.pathname.endsWith("/play"));

// Тест 1: посилання.
describe("картка: «Інформація»", () => {
  it("веде на сторінку твору в TMDB у новій вкладці", async () => {
    await open(cardOf({ info_url: "https://www.themoviedb.org/movie/438631?language=uk-UA" }));
    const link = screen.getByRole("link", { name: "Інформація" });
    expect(link).toHaveAttribute("href", "https://www.themoviedb.org/movie/438631?language=uk-UA");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
  });

  it("id твору нема → посилання на пошук TMDB за назвою, теж у новій вкладці", async () => {
    const search = "https://www.themoviedb.org/search?query=%D0%94%D1%8E%D0%BD%D0%B0&language=uk-UA";
    await open(cardOf({ info_url: search }));
    const link = screen.getByRole("link", { name: "Інформація" });
    expect(link).toHaveAttribute("href", search);
    expect(link).toHaveAttribute("target", "_blank");
  });
});

describe("картка: «Відтворити»", () => {
  it("тайтл у Jellyfin → посилання на нього в новій вкладці", async () => {
    await open(cardOf());
    const link = await playLink();
    expect(link).toHaveAttribute("href", JELLYFIN);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
  });

  it("питає Jellyfin про вибрану роздачу", async () => {
    await open(cardOf({ releases: [full({ id: "n", name: "Рік S02", hash: "n2" }), full({ id: "o", name: "Рік S01", hash: "o1" })] }));
    await playLink();
    expect(asked().map((url) => url.searchParams.get("release"))).toEqual(["n"]);
  });

  it("кілька роздач → відтворюється вибрана в перемикачі", async () => {
    const card = cardOf({ releases: [full({ id: "n", name: "Рік S02", hash: "n2" }), full({ id: "o", name: "Рік S01", hash: "o1" })] });
    await open(card, (release) => ready({ url: `http://192.168.1.20:8096/web/#/details?id=${release}` }));
    expect(await playLink()).toHaveAttribute("href", "http://192.168.1.20:8096/web/#/details?id=n");
    await userEvent.click(screen.getByRole("button", { name: "Рік S01" }));
    expect(await screen.findByRole("link", { name: "Відтворити" })).toHaveAttribute("href", "http://192.168.1.20:8096/web/#/details?id=o");
    expect(asked().map((url) => url.searchParams.get("release"))).toEqual(["n", "o"]);
  });

  it("тайтла вже нема на телевізорі → кнопка неактивна з поясненням, Jellyfin не питають", async () => {
    await open(cardOf({ available: false }));
    expect(screen.getByRole("button", { name: "Відтворити" })).toBeDisabled();
    expect(screen.getByText("Уже немає на телевізорі")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Відтворити" })).not.toBeInTheDocument();
    expect(asked()).toEqual([]);
  });

  it("Jellyfin ще не бачить тайтл → кнопка неактивна з поясненням", async () => {
    await open(cardOf(), { state: "not_seen", url: null, transcode: "unknown", reasons: [] });
    expect(await screen.findByText("Jellyfin ще не бачить файл")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Відтворити" })).toBeDisabled();
  });

  it("Jellyfin не відповідає → кнопка неактивна з поясненням", async () => {
    await open(cardOf(), { state: "jellyfin_down", url: null, transcode: "unknown", reasons: [] });
    expect(await screen.findByText("Jellyfin не відповідає")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Відтворити" })).toBeDisabled();
  });

  it("slate не відповів про відтворення → кнопка неактивна з поясненням", async () => {
    await open(cardOf(), () => json({}, 500));
    expect(await screen.findByText("Не вдалося перевірити Jellyfin")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Відтворити" })).toBeDisabled();
  });

  it("поки відповіді нема, кнопка неактивна", async () => {
    await open(cardOf(), () => new Promise<Response>(() => undefined) as unknown as Response);
    expect(screen.getByRole("button", { name: "Відтворити" })).toBeDisabled();
  });
});

// Тест 2: попап про перекодування.
describe("картка: попап про перекодування", () => {
  const yes: Play = ready({ transcode: "yes", reasons: ["браузер не вміє відео цього кодека", "браузер не вміє звук цього кодека"] });

  it("перекодування не потрібне → без попапа", async () => {
    await open(cardOf());
    await userEvent.click(await playLink());
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("перекодування потрібне → попап з причинами замість переходу", async () => {
    await open(cardOf(), yes);
    await userEvent.click(await playLink());
    const dialog = screen.getByRole("dialog", { name: "Потрібне перекодування" });
    expect(within(dialog).getByText("браузер не вміє відео цього кодека")).toBeInTheDocument();
    expect(within(dialog).getByText("браузер не вміє звук цього кодека")).toBeInTheDocument();
  });

  it("«Усе одно відкрити» → тайтл у Jellyfin у новій вкладці", async () => {
    await open(cardOf(), yes);
    await userEvent.click(await playLink());
    const link = within(screen.getByRole("dialog")).getByRole("link", { name: "Усе одно відкрити" });
    expect(link).toHaveAttribute("href", JELLYFIN);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
  });

  it("«Скасувати» закриває попап", async () => {
    await open(cardOf(), yes);
    await userEvent.click(await playLink());
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Скасувати" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("невідомо, чи потрібне перекодування → попап каже, що перевірити не вдалося", async () => {
    await open(cardOf(), ready({ transcode: "unknown" }));
    await userEvent.click(await playLink());
    const dialog = screen.getByRole("dialog", { name: "Не вдалося перевірити формат" });
    expect(within(dialog).getByText(/Невідомо, чи відтворить браузер цей файл без перекодування/)).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Усе одно відкрити" })).toHaveAttribute("href", JELLYFIN);
    expect(within(dialog).getByRole("button", { name: "Скасувати" })).toBeInTheDocument();
  });

  it("попап належить вибраній роздачі", async () => {
    const card = cardOf({ releases: [full({ id: "n", name: "Рік S02", hash: "n2" }), full({ id: "o", name: "Рік S01", hash: "o1" })] });
    await open(card, (release) => (release === "o" ? yes : ready()));
    await userEvent.click(await playLink());
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Рік S01" }));
    await userEvent.click(await screen.findByRole("link", { name: "Відтворити" }));
    expect(screen.getByRole("dialog", { name: "Потрібне перекодування" })).toBeInTheDocument();
  });
});
