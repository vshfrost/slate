import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { dropOnPage, file, GB, json, open, server, torrentWindow, view, work } from "./support/torrent";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const WHY = "швидкість роздачі 96 Мбіт/с, для перегляду потрібно 32 Мбіт/с";
const ready = (extra: Record<string, unknown>) => ({ stage: "ready", measured_mbps: 96, bitrate_mbps: 32, why: WHY, ...extra });

async function dropReady(state: Record<string, unknown>) {
  open(server([state]));
  dropOnPage([file()]);
  return torrentWindow();
}

describe("порада після заміру", () => {
  it("порада «стрім» — підсвічено «Стрімити», поруч причина з числами", async () => {
    const dialog = await dropReady(ready({ advice: "🟢 стрім" }));
    expect(within(dialog).getByText("Радимо стрімити")).toBeVisible();
    expect(within(dialog).getByText(WHY)).toBeVisible();
    expect(within(dialog).getByRole("button", { name: "Стрімити" })).toHaveAttribute("data-recommended", "true");
    expect(within(dialog).getByRole("button", { name: "Скачати" })).not.toHaveAttribute("data-recommended");
  });

  it("порада «скачати» — підсвічено «Скачати»", async () => {
    const dialog = await dropReady(ready({ advice: "🟢 скачати", why: "швидкість роздачі 20 Мбіт/с, для перегляду потрібно 80 Мбіт/с" }));
    expect(within(dialog).getByText("Радимо скачати")).toBeVisible();
    expect(within(dialog).getByText("швидкість роздачі 20 Мбіт/с, для перегляду потрібно 80 Мбіт/с")).toBeVisible();
    expect(within(dialog).getByRole("button", { name: "Скачати" })).toHaveAttribute("data-recommended", "true");
    expect(within(dialog).getByRole("button", { name: "Стрімити" })).not.toHaveAttribute("data-recommended");
  });

  it("порада «не брати» — нічого не підсвічено, але вибір лишається", async () => {
    const dialog = await dropReady(ready({ advice: "🔴 не брати (мало сідерів)", why: "швидкість роздачі 1 Мбіт/с, для перегляду потрібно 32 Мбіт/с" }));
    expect(within(dialog).getByText("🔴 не брати (мало сідерів)")).toBeVisible();
    expect(dialog.querySelector("[data-recommended]")).toBeNull();
    expect(within(dialog).getByRole("button", { name: "Стрімити" })).toBeEnabled();
    expect(within(dialog).getByRole("button", { name: "Скачати" })).toBeEnabled();
    expect(within(dialog).getByRole("button", { name: "Виріши за мене" })).toBeEnabled();
  });

  it("порада «мало даних» — нічого не підсвічено", async () => {
    const dialog = await dropReady(ready({ advice: "🔵 мало даних", why: null }));
    expect(within(dialog).getByText("🔵 мало даних")).toBeVisible();
    expect(dialog.querySelector("[data-recommended]")).toBeNull();
  });

  it("порада «скачати (мало даних)» — нічого не підсвічено: сервер її не виконує", async () => {
    const dialog = await dropReady(ready({ advice: "🔵 скачати (мало даних)", why: null }));
    expect(within(dialog).getByText("🔵 скачати (мало даних)")).toBeVisible();
    expect(dialog.querySelector("[data-recommended]")).toBeNull();
  });

  it("виміряти не вдалось — так і сказано, поради нема, вибір лишається", async () => {
    const dialog = await dropReady({ stage: "unmeasured" });
    expect(within(dialog).getByText("Виміряти швидкість не вдалось. Поради нема — вибери сам.")).toBeVisible();
    expect(dialog.querySelector("[data-recommended]")).toBeNull();
    for (const name of ["Стрімити", "Скачати", "Виріши за мене"]) {
      expect(within(dialog).getByRole("button", { name })).toBeEnabled();
    }
  });

  it("замір зірвався — причина, вибір лишається", async () => {
    const dialog = await dropReady({ stage: "failed", reason: "TorrServer не відповідає" });
    expect(within(dialog).getByText("TorrServer не відповідає")).toBeVisible();
    expect(within(dialog).getByRole("button", { name: "Стрімити" })).toBeEnabled();
    expect(within(dialog).getByRole("button", { name: "Скачати" })).toBeEnabled();
  });

  it("«Виріши за мене» і після заміру показує причину, якщо сервер не додав нічого", async () => {
    const dialog = await dropReady(ready({ advice: "🔴 не брати (мало сідерів)", auto: true, note: "Нічого не додано: порада — не брати" }));
    expect(within(dialog).getByText("Нічого не додано: порада — не брати")).toBeVisible();
  });
});

describe("диск і дублі", () => {
  it("не влізе на диск — «Скачати» неактивна з поясненням, «Стрімити» активна", async () => {
    const dialog = await dropReady({ fits: false, size: 200 * GB });
    expect(within(dialog).getByRole("button", { name: "Скачати" })).toBeDisabled();
    expect(within(dialog).getByRole("button", { name: "Стрімити" })).toBeEnabled();
    expect(within(dialog).getByText("Не влізе на диск — скачати не можна")).toBeVisible();
  });

  it("влізе на диск — так і сказано, «Скачати» активна", async () => {
    const dialog = await dropReady({ fits: true });
    expect(within(dialog).getByText("Вміститься на диску")).toBeVisible();
    expect(within(dialog).getByRole("button", { name: "Скачати" })).toBeEnabled();
  });

  it("уже додано — так і сказано", async () => {
    const dialog = await dropReady({ owned: "✅ вже на стрімі" });
    expect(within(dialog).getByText("✅ вже на стрімі")).toBeVisible();
  });

  it("ще не додано — про «вже» нічого не сказано", async () => {
    const dialog = await dropReady({ owned: null });
    expect(within(dialog).queryByText(/вже на/)).not.toBeInTheDocument();
  });
});

describe("після вибору й за браком часу", () => {
  it("додавання йде — кнопки неактивні", async () => {
    const dialog = await dropReady({ stage: "chosen", choice: "stream" });
    expect(within(dialog).getByText("Стрім додається")).toBeVisible();
    for (const name of ["Стрімити", "Скачати", "Виріши за мене"]) {
      expect(within(dialog).getByRole("button", { name })).toBeDisabled();
    }
  });

  it("15 хвилин без вибору — файл прибрано, кнопки неактивні, пояснення", async () => {
    const dialog = await dropReady({ stage: "expired" });
    expect(within(dialog).getByText("Файл прибрано, бо вибору не було 15 хвилин. Додай його знову.")).toBeVisible();
    expect(within(dialog).getByRole("button", { name: "Стрімити" })).toBeDisabled();
  });

  it("вибір після прибирання (409) — текст помилки сервера, вікно лишається", async () => {
    open(server([{}], ({ method, path }) =>
      method === "POST" && path === "/torrent-files/f1/choice" ? json({ code: "conflict", message: "Вибір уже зроблено" }, 409) : undefined));
    dropOnPage([file()]);
    await userEvent.setup().click(within(await torrentWindow()).getByRole("button", { name: "Стрімити" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Вибір уже зроблено");
    expect(screen.getByRole("dialog", { name: "Додати з .torrent" })).toBeVisible();
  });
});

describe("помилки файлу", () => {
  const refuse = (message: string) => open(({ method }) => (method === "POST" ? json({ code: "invalid_value", message }, 422) : json({}, 404)));

  it.each(["це не файл .torrent", "файл .torrent пошкоджено", "у торренті нема відео"])("сервер відмовив — «%s»: текст у вікні, вибору нема", async (message) => {
    refuse(message);
    dropOnPage([file()]);
    const dialog = await screen.findByRole("dialog", { name: "Не вдалося відкрити" });
    expect(within(dialog).getByRole("alert")).toHaveTextContent(message);
    expect(within(dialog).queryByRole("button", { name: "Стрімити" })).not.toBeInTheDocument();
    await userEvent.setup().click(within(dialog).getByRole("button", { name: "Закрити" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("файл більший за 10 МБ — відмова без надсилання", async () => {
    const { calls } = open(server([{}]));
    dropOnPage([file("Великий.torrent", 10 * 1024 ** 2 + 1)]);
    expect(await screen.findByRole("alert")).toHaveTextContent("файл .torrent більший за 10 МБ");
    expect(calls.filter((c) => c.path.startsWith("/torrent-files"))).toHaveLength(0);
  });

  it("мережа впала — «Не вдалося надіслати файл»", async () => {
    open(({ method }) => (method === "POST" ? new Error("offline") : json({}, 404)));
    dropOnPage([file()]);
    expect(await screen.findByRole("alert")).toHaveTextContent("Не вдалося надіслати файл. Спробуй ще раз.");
  });

  it("поки файл читається — «Читаємо файл…»", async () => {
    open(() => new Promise<Response>(() => undefined));
    dropOnPage([file()]);
    expect(await screen.findByText("Читаємо файл…")).toBeVisible();
  });
});

describe("«Інший твір»: збої", () => {
  it("нічого не знайдено — так і сказано", async () => {
    open(server([{}], ({ path }) => (path === "/torrent-files/f1/works" ? json([]) : undefined)));
    dropOnPage([file()]);
    const dialog = await torrentWindow();
    const user = userEvent.setup();
    await user.click(within(dialog).getByRole("button", { name: "Інший твір" }));
    await user.type(within(dialog).getByRole("textbox", { name: "Назва твору" }), "Нема такого{Enter}");
    expect(await within(dialog).findByText("Нічого не знайдено")).toBeVisible();
  });

  it("каталог мовчить, вибір не вдався — текст помилки, твір не змінився", async () => {
    const other = work({ tmdb_id: 99, title: "Початок світу", year: 1999 });
    open(server([{}], ({ method, path }) => {
      if (path === "/torrent-files/f1/works") return json([other]);
      if (method === "PUT") return json({ code: "conflict", message: "Вибір уже зроблено" }, 409);
      return undefined;
    }));
    dropOnPage([file()]);
    const dialog = await torrentWindow();
    const user = userEvent.setup();
    await user.click(within(dialog).getByRole("button", { name: "Інший твір" }));
    await user.type(within(dialog).getByRole("textbox", { name: "Назва твору" }), "Початок{Enter}");
    await user.click(await within(dialog).findByRole("button", { name: "Початок світу (1999)" }));
    expect(await within(dialog).findByText("Вибір уже зроблено")).toBeVisible();
    expect(within(dialog).getByText("Початок (2010)")).toBeVisible();
  });

  it("збій опитування стану — «Не вдалося оновити стан», вибір лишається", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let posted = false;
    open(({ method, path }) => {
      if (method === "POST" && path === "/torrent-files") { posted = true; return json(view(), 201); }
      return posted ? new Error("offline") : json({}, 404);
    });
    dropOnPage([file()]);
    const dialog = await torrentWindow();
    await act(() => vi.advanceTimersByTimeAsync(2000));
    await waitFor(() => { expect(within(dialog).getByText("Не вдалося оновити стан")).toBeVisible(); });
    expect(within(dialog).getByRole("button", { name: "Стрімити" })).toBeEnabled();
  });
});
