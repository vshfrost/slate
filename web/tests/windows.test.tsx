import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it, vi } from "vitest";

import { Menu } from "../src/Menu";
import { Badge, type BadgeState } from "../src/ui/Badge";
import { Button } from "../src/ui/Button";
import { EmptyState } from "../src/ui/EmptyState";
import { Field } from "../src/ui/Field";
import { NoPoster } from "../src/ui/NoPoster";
import { Progress } from "../src/ui/Progress";
import { Tabs } from "../src/ui/Tabs";
import { Window } from "../src/ui/Window";

// Два вікна одне над одним: друге відкриває кнопка першого.
function Stack() {
  const [first, setFirst] = useState(false);
  const [second, setSecond] = useState(false);
  return (
    <>
      <button type="button" onClick={() => { setFirst(true); }}>Відкрити перше</button>
      {first && (
        <Window title="Перше" onClose={() => { setFirst(false); }}>
          <button type="button" onClick={() => { setSecond(true); }}>Відкрити друге</button>
          <button type="button">Остання у першому</button>
        </Window>
      )}
      {second && (
        <Window title="Друге" onClose={() => { setSecond(false); }}>
          <p>Текст другого</p>
        </Window>
      )}
    </>
  );
}

describe("вікно", () => {
  it("має назву, заголовок і кнопку «Закрити»", () => {
    render(<Window title="Кабінет" onClose={() => undefined}><p>Вміст</p></Window>);
    const dialog = screen.getByRole("dialog", { name: "Кабінет" });
    expect(within(dialog).getByRole("heading", { name: "Кабінет" })).toBeVisible();
    expect(within(dialog).getByRole("button", { name: "Закрити" })).toBeVisible();
    expect(within(dialog).getByText("Вміст")).toBeVisible();
  });

  it("«Закрити» викликає onClose", async () => {
    const onClose = vi.fn();
    render(<Window title="Кабінет" onClose={onClose} />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Закрити" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("Escape закриває вікно", async () => {
    const onClose = vi.fn();
    render(<Window title="Кабінет" onClose={onClose} />);
    await userEvent.setup().keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("після відкриття фокус уже у вікні", () => {
    render(<Window title="Кабінет" onClose={() => undefined}><button type="button">Дія</button></Window>);
    expect(screen.getByRole("dialog")).toContainElement(document.activeElement as HTMLElement);
  });

  it("Escape закриває лише верхнє вікно", async () => {
    render(<Stack />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Відкрити перше" }));
    await user.click(screen.getByRole("button", { name: "Відкрити друге" }));
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "Друге" })).not.toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Перше" })).toBeVisible();
  });

  it("закрите верхнє вікно повертає фокус на кнопку, що його відкрила", async () => {
    render(<Stack />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Відкрити перше" }));
    await user.click(screen.getByRole("button", { name: "Відкрити друге" }));
    await user.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "Відкрити друге" })).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "Відкрити перше" })).toHaveFocus();
  });

  it("Tab з останнього елемента вікна йде на перший, а не за вікно", async () => {
    render(<Stack />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Відкрити перше" }));
    const dialog = screen.getByRole("dialog", { name: "Перше" });
    const inside = within(dialog).getAllByRole("button");
    inside[inside.length - 1]?.focus();
    await user.tab();
    expect(inside[0]).toHaveFocus();
  });

  it("Shift+Tab з першого елемента вікна йде на останній", async () => {
    render(<Stack />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Відкрити перше" }));
    const inside = within(screen.getByRole("dialog", { name: "Перше" })).getAllByRole("button");
    inside[0]?.focus();
    await user.tab({ shift: true });
    expect(inside[inside.length - 1]).toHaveFocus();
  });
});

describe("меню: лічильник і вікна", () => {
  const menu = (unread?: number) => {
    const router = createMemoryRouter(
      [{ path: "/", element: <Menu {...(unread === undefined ? {} : { unread })} /> }],
      { initialEntries: ["/"] },
    );
    render(<RouterProvider router={router} />);
  };

  it("на дзвіночку видно число нових і воно є в назві", () => {
    menu(3);
    const bell = screen.getByRole("button", { name: "Сповіщення, нових: 3" });
    expect(bell).toHaveTextContent("3");
  });

  it("нових нема → лічильника нема, назва проста", () => {
    menu(0);
    expect(screen.getByRole("button", { name: "Сповіщення" })).not.toHaveTextContent(/\d/);
  });

  it("понад 99 нових → «99+»", () => {
    menu(150);
    expect(screen.getByRole("button", { name: "Сповіщення, нових: 150" })).toHaveTextContent("99+");
  });

  it("Escape закриває вікно меню й фокус повертається на кнопку", async () => {
    menu();
    const user = userEvent.setup();
    const search = screen.getByRole("button", { name: "Пошук" });
    await user.click(search);
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(search).toHaveFocus();
  });
});

describe("кнопка", () => {
  it("за замовчуванням type=button і не надсилає форму", async () => {
    const onSubmit = vi.fn((event: React.SyntheticEvent) => { event.preventDefault(); });
    render(<form onSubmit={onSubmit}><Button>Зберегти</Button></form>);
    await userEvent.setup().click(screen.getByRole("button", { name: "Зберегти" }));
    expect(screen.getByRole("button", { name: "Зберегти" })).toHaveAttribute("type", "button");
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("Enter і пробіл натискають кнопку", async () => {
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Далі</Button>);
    const user = userEvent.setup();
    await user.tab();
    await user.keyboard("{Enter}");
    await user.keyboard(" ");
    expect(onClick).toHaveBeenCalledTimes(2);
  });

  it("вимкнена кнопка не натискається", async () => {
    const onClick = vi.fn();
    render(<Button disabled onClick={onClick}>Далі</Button>);
    await userEvent.setup().click(screen.getByRole("button", { name: "Далі" }));
    expect(onClick).not.toHaveBeenCalled();
  });
});

describe("поле", () => {
  it("підпис пов'язаний з полем", async () => {
    render(<Field label="Назва" />);
    await userEvent.setup().type(screen.getByLabelText("Назва"), "Початок");
    expect(screen.getByLabelText("Назва")).toHaveValue("Початок");
  });

  it("помилка читається разом з полем і оголошується", () => {
    render(<Field label="Адреса" error="Потрібна адреса" />);
    const input = screen.getByLabelText("Адреса");
    expect(input).toBeInvalid();
    expect(input).toHaveAccessibleDescription("Потрібна адреса");
    expect(screen.getByRole("alert")).toHaveTextContent("Потрібна адреса");
  });
});

describe("вкладки", () => {
  const tabs = [
    { id: "note", label: "Нотатка", content: <p>Текст нотатки</p> },
    { id: "file", label: "Файл", content: <p>Про файл</p> },
    { id: "history", label: "Історія", content: <p>Журнал</p> },
  ];

  it("перша вкладка вибрана, видно лише її панель", () => {
    render(<Tabs label="Картка" tabs={tabs} />);
    expect(screen.getByRole("tab", { name: "Нотатка" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel", { name: "Нотатка" })).toHaveTextContent("Текст нотатки");
    expect(screen.queryByText("Про файл")).not.toBeInTheDocument();
  });

  it("стрілка праворуч переходить на наступну й показує її панель", async () => {
    render(<Tabs label="Картка" tabs={tabs} />);
    const user = userEvent.setup();
    await user.tab();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Файл" })).toHaveFocus();
    expect(screen.getByRole("tabpanel", { name: "Файл" })).toHaveTextContent("Про файл");
  });

  it("стрілка ліворуч з першої йде на останню, End і Home — на краї", async () => {
    render(<Tabs label="Картка" tabs={tabs} />);
    const user = userEvent.setup();
    await user.tab();
    await user.keyboard("{ArrowLeft}");
    expect(screen.getByRole("tab", { name: "Історія" })).toHaveFocus();
    await user.keyboard("{Home}");
    expect(screen.getByRole("tab", { name: "Нотатка" })).toHaveFocus();
    await user.keyboard("{End}");
    expect(screen.getByRole("tab", { name: "Історія" })).toHaveFocus();
  });

  it("Tab з вкладок іде у панель, а не на сусідню вкладку", async () => {
    render(<Tabs label="Картка" tabs={tabs} />);
    const user = userEvent.setup();
    await user.tab();
    expect(screen.getByRole("tab", { name: "Нотатка" })).toHaveFocus();
    expect(screen.getByRole("tab", { name: "Файл" })).toHaveAttribute("tabindex", "-1");
  });
});

describe("значки", () => {
  const names: [BadgeState, string][] = [
    ["available", "Доступно"],
    ["watched", "Переглянуто"],
    ["wishlist", "Додано з листа очікування"],
    ["found", "Знайдено"],
    ["waiting", "Ще чекаємо"],
  ];

  it.each(names)("стан %s має назву «%s»", (state, name) => {
    render(<Badge state={state} />);
    expect(screen.getByRole("img", { name })).toBeVisible();
  });

  it("скачується → назва з відсотком", () => {
    render(<Badge state="downloading" percent={42} />);
    expect(screen.getByRole("img", { name: "Скачується, 42%" })).toHaveTextContent("42%");
  });
});

describe("смуга прогресу", () => {
  it("має назву й значення", () => {
    render(<Progress label="Перевірено 3 з 8" value={37} />);
    const bar = screen.getByRole("progressbar", { name: "Перевірено 3 з 8" });
    expect(bar).toHaveAttribute("aria-valuenow", "37");
    expect(bar).toHaveAttribute("aria-valuemin", "0");
    expect(bar).toHaveAttribute("aria-valuemax", "100");
  });

  it("значення поза 0–100 обрізається", () => {
    render(<Progress label="Заміри" value={140} />);
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "100");
  });
});

describe("порожній стан і заглушка", () => {
  it("порожній стан читається як статус", () => {
    render(<EmptyState>Тут поки нічого немає</EmptyState>);
    expect(screen.getByRole("status")).toHaveTextContent("Тут поки нічого немає");
  });

  it("«Без постера» — зображення з назвою, окремого тексту нема", () => {
    const { container } = render(<NoPoster />);
    const image = screen.getByRole("img", { name: "Без постера" });
    expect(image).toHaveAttribute("src");
    expect(image.getAttribute("src")).not.toMatch(/^https?:/);
    expect(container).not.toHaveTextContent("Без постера");
  });
});
