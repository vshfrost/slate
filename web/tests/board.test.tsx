import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { routes } from "../src/routes";
import { Section } from "../src/Section";

type Reply = Response | Error;
type Responder = (path: string) => Reply | Promise<Reply>;

const json = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const notFound = (): Response => json({ code: "not_found" }, 404);

const MENU = ["Пошук", "Додати роздачу", "Лист очікування", "Сповіщення", "Кабінет"];
const ADDRESSES: [string, string][] = [
  ["/", "Тайтли"],
  ["/title/7", "Тайтл"],
  ["/search/abc", "Пошук у мережі"],
  ["/wait", "Лист очікування"],
  ["/account", "Кабінет"],
];

// Мережа — межа: підміняється лише fetch.
function stubNetwork(responder: Responder) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | URL | Request) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const reply = await responder(new URL(url, "http://slate.test").pathname);
      if (reply instanceof Error) throw reply;
      return reply;
    }),
  );
}

function open(path: string, responder: Responder = notFound) {
  stubNetwork(responder);
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}

// Загальний розділ без власного вмісту: лист очікування має власну сторінку, а стани розділу лишаються тут.
function openSection(responder: Responder) {
  stubNetwork(responder);
  render(<Section title="Розділ" path="/board/waitlist" />);
}

const menu = () => screen.getByRole("navigation", { name: "Меню" });
const section = (name: string) => screen.findByRole("heading", { level: 1, name });

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("меню", () => {
  it.each(ADDRESSES)("на %s видно всі п'ять пунктів із назвами", async (path, heading) => {
    open(path);
    await section(heading);
    for (const name of MENU) {
      expect(within(menu()).getByRole(name === "Лист очікування" || name === "Кабінет" ? "link" : "button", { name })).toBeVisible();
    }
  });

  it("Tab проходить пункти згори донизу: пошук, додати, лист очікування, сповіщення, кабінет", async () => {
    open("/");
    await section("Тайтли");
    const user = userEvent.setup();
    for (const name of MENU) {
      await user.tab();
      expect(document.activeElement).toHaveAccessibleName(name);
    }
  });

  it("Enter на «Кабінет» відкриває кабінет", async () => {
    const router = open("/");
    await section("Тайтли");
    const user = userEvent.setup();
    within(menu()).getByRole("link", { name: "Кабінет" }).focus();
    await user.keyboard("{Enter}");
    await section("Кабінет");
    expect(router.state.location.pathname).toBe("/account");
  });

  it("«Пошук» відкриває вікно з назвою, «Закрити» ховає його", async () => {
    open("/");
    await section("Тайтли");
    const user = userEvent.setup();
    await user.click(within(menu()).getByRole("button", { name: "Пошук" }));
    const dialog = screen.getByRole("dialog", { name: "Пошук" });
    await user.click(within(dialog).getByRole("button", { name: "Закрити" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("адреси", () => {
  it.each(ADDRESSES)("%s відкривається напряму на своєму розділі", async (path, heading) => {
    const router = open(path);
    expect(await section(heading)).toBeVisible();
    expect(router.state.location.pathname).toBe(path);
  });

  it("невідома адреса → «Сторінку не знайдено» і посилання на борду", async () => {
    open("/nothing/here");
    expect(await screen.findByText("Сторінку не знайдено")).toBeVisible();
    expect(screen.getByRole("link", { name: "На борду" })).toHaveAttribute("href", "/");
  });

  it("«Назад» після переходу з борди в лист очікування повертає на борду", async () => {
    const router = open("/");
    await section("Тайтли");
    const user = userEvent.setup();
    await user.click(within(menu()).getByRole("link", { name: "Лист очікування" }));
    await section("Лист очікування");
    await router.navigate(-1);
    await section("Тайтли");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
  });
});

describe("стани розділу", () => {
  it("поки дані йдуть — «Завантаження…»", async () => {
    openSection(() => new Promise<Reply>(() => undefined));
    expect(await screen.findByRole("status")).toHaveTextContent("Завантаження…");
  });

  it("сервер каже, що даних нема (404) → «Тут поки нічого немає»", async () => {
    openSection(notFound);
    expect(await screen.findByRole("status")).toHaveTextContent("Тут поки нічого немає");
  });

  it("порожній список → «Тут поки нічого немає»", async () => {
    openSection(() => json([]));
    expect(await screen.findByRole("status")).toHaveTextContent("Тут поки нічого немає");
  });

  it("є два записи → «Записів: 2»", async () => {
    openSection(() => json([{ id: 1 }, { id: 2 }]));
    expect(await screen.findByRole("status")).toHaveTextContent("Записів: 2");
  });

  it("API не відповідає → помилка з кнопкою «Повторити»", async () => {
    open("/", () => new TypeError("Failed to fetch"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Не вдалося завантажити");
    expect(screen.getByRole("button", { name: "Повторити" })).toBeVisible();
  });

  it("сервер відповів помилкою 500 → така сама помилка", async () => {
    open("/account", () => json({ code: "internal_error" }, 500));
    expect(await screen.findByRole("alert")).toHaveTextContent("Не вдалося завантажити");
  });

  it("«Повторити» питає API ще раз, і дані з'являються", async () => {
    let calls = 0;
    openSection(() => {
      calls += 1;
      return calls === 1 ? new TypeError("Failed to fetch") : json([{ id: 1 }]);
    });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Повторити" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Записів: 1");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("під час помилки меню лишається видимим", async () => {
    open("/", () => new TypeError("Failed to fetch"));
    await screen.findByRole("alert");
    expect(within(menu()).getByRole("link", { name: "Кабінет" })).toBeVisible();
  });
});
