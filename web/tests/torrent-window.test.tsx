import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { dropOnPage, file, json, menu, open, server, torrentWindow, view, work } from "./support/torrent";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const reducedMotion = (reduced: boolean) => {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: reduced && query.includes("prefers-reduced-motion"),
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
};

const contour = () => screen.getByTestId("edge").querySelector("path")?.getAttribute("d");

describe("плюс і перетягування: скляне вікно й контур", () => {
  it("плюс у меню відкриває скляне вікно «Вибрати файл» і контур по краю екрана", async () => {
    reducedMotion(false);
    open(() => json([]));
    await userEvent.setup().click(within(menu()).getByRole("button", { name: "Додати роздачу" }));
    const zone = screen.getByRole("dialog", { name: "Додати роздачу" });
    expect(within(zone).getByRole("button", { name: "Вибрати файл" })).toBeVisible();
    expect(screen.getByTestId("edge")).toBeInTheDocument();
  });

  it("файл над сторінкою показує те саме вікно й контур, а коли файл пішов — вони зникають", () => {
    reducedMotion(false);
    open(() => json([]));
    expect(screen.queryByTestId("edge")).not.toBeInTheDocument();
    fireEvent.dragEnter(document.body, { dataTransfer: { files: [], types: ["Files"] } });
    expect(screen.getByRole("dialog", { name: "Додати роздачу" })).toBeVisible();
    expect(screen.getByTestId("edge")).toBeInTheDocument();
    fireEvent.dragLeave(document.body, { dataTransfer: { files: [], types: ["Files"] }, relatedTarget: null });
    expect(screen.queryByRole("dialog", { name: "Додати роздачу" })).not.toBeInTheDocument();
    expect(screen.queryByTestId("edge")).not.toBeInTheDocument();
  });

  it("перетягування тексту, а не файлу, вікна не відкриває", () => {
    reducedMotion(false);
    open(() => json([]));
    fireEvent.dragEnter(document.body, { dataTransfer: { files: [], types: ["text/plain"] } });
    expect(screen.queryByRole("dialog", { name: "Додати роздачу" })).not.toBeInTheDocument();
    fireEvent.dragEnter(document.body, { dataTransfer: { files: [], types: ["Files"] } });
    expect(screen.getByRole("dialog", { name: "Додати роздачу" })).toBeVisible();
  });

  it("контур рухається", async () => {
    reducedMotion(false);
    vi.useFakeTimers({ shouldAdvanceTime: true });
    open(() => json([]));
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(within(menu()).getByRole("button", { name: "Додати роздачу" }));
    const before = contour();
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(contour()).not.toBe(before);
  });

  it("зі зменшенням руху контур нерухомий", async () => {
    reducedMotion(true);
    vi.useFakeTimers({ shouldAdvanceTime: true });
    open(() => json([]));
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(within(menu()).getByRole("button", { name: "Додати роздачу" }));
    const before = contour();
    expect(before).toBeTruthy();
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(contour()).toBe(before);
  });

  it("Escape закриває вікно файлу, нічого не надсилаючи", async () => {
    reducedMotion(false);
    const { calls } = open(() => json([]));
    const user = userEvent.setup();
    await user.click(within(menu()).getByRole("button", { name: "Додати роздачу" }));
    expect(screen.getByRole("dialog", { name: "Додати роздачу" })).toBeVisible();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "Додати роздачу" })).not.toBeInTheDocument();
    expect(calls.filter((c) => c.path.startsWith("/torrent-files"))).toHaveLength(0);
  });
});

describe("файл у вікні: назва, розмір, файли, твір", () => {
  it("файл, скинутий будь-де на сторінці, іде на сервер і відкриває вікно з даними", async () => {
    reducedMotion(false);
    const { calls } = open(server([{}]));
    const dropped = file();
    dropOnPage([dropped]);
    const dialog = await torrentWindow();
    const post = calls.find((c) => c.method === "POST");
    expect(post?.path).toBe("/torrent-files");
    expect(post?.body).toBe(dropped);
    expect(within(dialog).getByText("Inception.2010.2160p.UHD.BluRay")).toBeVisible();
    expect(within(dialog).getByText(/26 ГБ/)).toBeVisible();
    expect(within(dialog).getByText("Файли роздачі · 2")).toBeVisible();
    expect(within(dialog).getByText("Inception.2010.mkv")).toBeInTheDocument();
    expect(within(dialog).getByText("Inception.2010.uk.srt")).toBeInTheDocument();
    expect(within(dialog).getByText("Початок (2010)")).toBeVisible();
    expect(screen.queryByRole("dialog", { name: "Додати роздачу" })).not.toBeInTheDocument();
  });

  it("файл, вибраний кнопкою «Вибрати файл», відкриває те саме вікно", async () => {
    reducedMotion(false);
    const { calls } = open(server([{}]));
    const user = userEvent.setup();
    await user.click(within(menu()).getByRole("button", { name: "Додати роздачу" }));
    await user.click(screen.getByRole("button", { name: "Вибрати файл" }));
    const picked = file("Інший.torrent");
    await user.upload(screen.getByLabelText("Файл .torrent"), picked);
    const dialog = await torrentWindow();
    expect(calls.find((c) => c.method === "POST")?.body).toBe(picked);
    expect(within(dialog).getByText("Початок (2010)")).toBeVisible();
  });

  it("кілька файлів — береться перший, про решту сказано", async () => {
    reducedMotion(false);
    const { calls } = open(server([{}]));
    const first = file("Перший.torrent");
    dropOnPage([first, file("Другий.torrent"), file("Третій.torrent")]);
    const dialog = await torrentWindow();
    expect(calls.filter((c) => c.method === "POST")).toHaveLength(1);
    expect(calls.find((c) => c.method === "POST")?.body).toBe(first);
    expect(within(dialog).getByText("Взято лише перший файл, ще 2 пропущено")).toBeVisible();
  });

  it("один файл — про решту нічого не сказано", async () => {
    reducedMotion(false);
    open(server([{}]));
    dropOnPage([file()]);
    const dialog = await torrentWindow();
    expect(within(dialog).queryByText(/пропущено/)).not.toBeInTheDocument();
  });

  it("твір не впізнано — так і сказано", async () => {
    reducedMotion(false);
    open(server([{ work: null, options: [], doubt: false }]));
    dropOnPage([file()]);
    expect(await screen.findByText("Твір не впізнано")).toBeVisible();
  });

  it("каталог не певен — сказано, що твір під сумнівом", async () => {
    reducedMotion(false);
    open(server([{ doubt: true, work: null, options: [work(), work({ tmdb_id: 1, title: "Початок. Нова ера", year: 2024 })] }]));
    dropOnPage([file()]);
    expect(await screen.findByText("Не певні, що це за твір")).toBeVisible();
  });
});

describe("вибір: «Стрімити», «Скачати», «Виріши за мене»", () => {
  it("усі три активні одразу, ще до заміру", async () => {
    reducedMotion(false);
    open(server([{ stage: "connecting" }]));
    dropOnPage([file()]);
    const dialog = await torrentWindow();
    for (const name of ["Стрімити", "Скачати", "Виріши за мене"]) {
      expect(within(dialog).getByRole("button", { name })).toBeEnabled();
    }
  });

  it("«Стрімити» шле stream і каже, що додається", async () => {
    reducedMotion(false);
    const { calls } = open(server([{}], ({ method, path }) =>
      method === "POST" && path === "/torrent-files/f1/choice" ? json(view({ stage: "chosen", choice: "stream" })) : undefined));
    dropOnPage([file()]);
    await userEvent.setup().click(within(await torrentWindow()).getByRole("button", { name: "Стрімити" }));
    expect(await screen.findByText("Стрім додається")).toBeVisible();
    expect(calls.find((c) => c.path === "/torrent-files/f1/choice")).toEqual({
      method: "POST", path: "/torrent-files/f1/choice", search: "", body: { action: "stream" },
    });
    expect(screen.getByRole("button", { name: "Стрімити" })).toBeDisabled();
  });

  it("«Скачати» шле download", async () => {
    reducedMotion(false);
    const { calls } = open(server([{}], ({ method, path }) =>
      method === "POST" && path === "/torrent-files/f1/choice" ? json(view({ stage: "chosen", choice: "download" })) : undefined));
    dropOnPage([file()]);
    await userEvent.setup().click(within(await torrentWindow()).getByRole("button", { name: "Скачати" }));
    expect(await screen.findByText("Скачування додається")).toBeVisible();
    expect(calls.find((c) => c.path === "/torrent-files/f1/choice")?.body).toEqual({ action: "download" });
  });

  it("«Виріши за мене» шле auto, кнопка стає «Додамо після заміру», вікно лишається", async () => {
    reducedMotion(false);
    const { calls } = open(server([{}], ({ method, path }) =>
      method === "POST" && path === "/torrent-files/f1/choice" ? json(view({ auto: true })) : undefined));
    dropOnPage([file()]);
    await userEvent.setup().click(within(await torrentWindow()).getByRole("button", { name: "Виріши за мене" }));
    expect(await screen.findByRole("button", { name: "Додамо після заміру" })).toBeDisabled();
    expect(calls.find((c) => c.path === "/torrent-files/f1/choice")?.body).toEqual({ action: "auto" });
    expect(screen.getByRole("dialog", { name: "Додати з .torrent" })).toBeVisible();
  });

  it("вікно закрито без вибору — нічого не додано", async () => {
    reducedMotion(false);
    const { calls } = open(server([{}]));
    dropOnPage([file()]);
    const dialog = await torrentWindow();
    await userEvent.setup().click(within(dialog).getByRole("button", { name: "Закрити" }));
    expect(screen.queryByRole("dialog", { name: "Додати з .torrent" })).not.toBeInTheDocument();
    expect(calls.filter((c) => c.method !== "GET" && c.path !== "/torrent-files")).toHaveLength(0);
  });

  it("після закриття стан більше не опитується", async () => {
    reducedMotion(false);
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { calls } = open(server([{}]));
    dropOnPage([file()]);
    const dialog = await torrentWindow();
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(within(dialog).getByRole("button", { name: "Закрити" }));
    // Лише стан файлу: порожня стіна під вікном теж оновлюється й має власні запити.
    const polls = () => calls.filter((c) => c.method === "GET" && c.path === "/torrent-files/f1");
    const before = polls().length;
    await act(() => vi.advanceTimersByTimeAsync(10_000));
    expect(polls()).toHaveLength(before);
  });
});

describe("замір: три етапи", () => {
  it("підключення, швидкість і читання відео — три етапи, поточний позначено", async () => {
    reducedMotion(false);
    vi.useFakeTimers({ shouldAdvanceTime: true });
    open(server([{ stage: "connecting" }, { stage: "measuring" }, { stage: "reading" }]));
    dropOnPage([file()]);
    const dialog = await torrentWindow();
    for (const step of ["Підключаємося до роздачі…", "Міряємо швидкість…", "Читаємо відео…"]) {
      expect(within(dialog).getByText(step)).toBeInTheDocument();
    }
    expect(within(dialog).getByText("Етап 1 з 3")).toBeVisible();
    expect(within(dialog).getByText("Підключаємося до роздачі…")).toHaveAttribute("aria-current", "step");
    await act(() => vi.advanceTimersByTimeAsync(1600));
    expect(await within(dialog).findByText("Етап 2 з 3")).toBeVisible();
    expect(within(dialog).getByText("Міряємо швидкість…")).toHaveAttribute("aria-current", "step");
    await act(() => vi.advanceTimersByTimeAsync(1600));
    expect(await within(dialog).findByText("Етап 3 з 3")).toBeVisible();
    expect(within(dialog).getByText("Читаємо відео…")).toHaveAttribute("aria-current", "step");
  });

  it("замір скінчився — опитування припиняється", async () => {
    reducedMotion(false);
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { calls } = open(server([{ stage: "measuring" }, { stage: "ready", advice: "🟢 стрім", measured_mbps: 96, bitrate_mbps: 32, why: "швидкість роздачі 96 Мбіт/с, для перегляду потрібно 32 Мбіт/с" }]));
    dropOnPage([file()]);
    await torrentWindow();
    await act(() => vi.advanceTimersByTimeAsync(2000));
    await waitFor(() => { expect(screen.getByText("Радимо стрімити")).toBeVisible(); });
    // Лише стан файлу: порожня стіна під вікном теж оновлюється й має власні запити.
    const polls = () => calls.filter((c) => c.method === "GET" && c.path === "/torrent-files/f1");
    const before = polls().length;
    await act(() => vi.advanceTimersByTimeAsync(10_000));
    expect(polls()).toHaveLength(before);
  });
});

describe("«Інший твір»: пошук за назвою і вибір", () => {
  const other = work({ tmdb_id: 99, title: "Початок світу", year: 1999 });

  it("пошук за назвою показує твори, вибір ставить твір у вікно", async () => {
    reducedMotion(false);
    const { calls } = open(server([{}], ({ method, path }) => {
      if (method === "GET" && path === "/torrent-files/f1/works") return json([other]);
      if (method === "PUT" && path === "/torrent-files/f1/work") return json(view({ work: other, options: [other] }));
      return undefined;
    }));
    dropOnPage([file()]);
    const dialog = await torrentWindow();
    const user = userEvent.setup();
    await user.click(within(dialog).getByRole("button", { name: "Інший твір" }));
    await user.type(within(dialog).getByRole("textbox", { name: "Назва твору" }), "Початок світу");
    await user.click(within(dialog).getByRole("button", { name: "Знайти" }));
    await user.click(await within(dialog).findByRole("button", { name: "Початок світу (1999)" }));
    expect(await within(dialog).findByText("Початок світу (1999)")).toBeVisible();
    const search = calls.find((c) => c.path === "/torrent-files/f1/works");
    expect(new URLSearchParams(search?.search).get("query")).toBe("Початок світу");
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ tmdb_id: 99, kind: "movie" });
    expect(within(dialog).queryByRole("textbox", { name: "Назва твору" })).not.toBeInTheDocument();
  });

  it("Enter у полі теж шукає", async () => {
    reducedMotion(false);
    const { calls } = open(server([{}], ({ path }) => (path === "/torrent-files/f1/works" ? json([other]) : undefined)));
    dropOnPage([file()]);
    const dialog = await torrentWindow();
    const user = userEvent.setup();
    await user.click(within(dialog).getByRole("button", { name: "Інший твір" }));
    await user.type(within(dialog).getByRole("textbox", { name: "Назва твору" }), "Початок{Enter}");
    expect(await within(dialog).findByRole("button", { name: "Початок світу (1999)" })).toBeVisible();
    expect(calls.some((c) => c.path === "/torrent-files/f1/works")).toBe(true);
  });

  it("вибір твору не додає роздачу", async () => {
    reducedMotion(false);
    const { calls } = open(server([{}], ({ method, path }) => {
      if (path === "/torrent-files/f1/works") return json([other]);
      if (method === "PUT") return json(view({ work: other }));
      return undefined;
    }));
    dropOnPage([file()]);
    const dialog = await torrentWindow();
    const user = userEvent.setup();
    await user.click(within(dialog).getByRole("button", { name: "Інший твір" }));
    await user.type(within(dialog).getByRole("textbox", { name: "Назва твору" }), "Початок{Enter}");
    await user.click(await within(dialog).findByRole("button", { name: "Початок світу (1999)" }));
    expect(calls.some((c) => c.path.endsWith("/choice"))).toBe(false);
  });
});
