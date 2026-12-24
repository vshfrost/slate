import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { bare, board, cardOf, full, openAt, type TitleCard } from "./support/title";

afterEach(() => {
  vi.unstubAllGlobals();
});

const open = async (card: TitleCard) => {
  openAt(`/title/${card.id}`, board(card));
  await screen.findByRole("heading", { level: 1, name: card.title });
  // Першою відкривається «Нотатка»; ці тести дивляться на дані файлу.
  await userEvent.click(screen.getByRole("tab", { name: "Файл" }));
};
// Значення рядка вкладки «Файл» за підписом.
const row = (label: string): HTMLElement => {
  const value = screen.getByText(label, { selector: "dt" }).nextElementSibling;
  if (!(value instanceof HTMLElement)) throw new Error(`Нема значення для «${label}»`);
  return value;
};
const openTab = async (name: string) => {
  await userEvent.click(screen.getByRole("tab", { name }));
};

describe("картка: шапка", () => {
  it("назва, рік, якість, мови аудіо й стан", async () => {
    await open(cardOf({ available: true, downloading: 42, watched: true }));
    expect(screen.getByRole("heading", { level: 1, name: "Дюна" })).toBeInTheDocument();
    expect(screen.getByText("2021")).toBeInTheDocument();
    expect(screen.getByText("2160p")).toBeInTheDocument();
    expect(screen.getByText("UA, EN")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Доступно" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Скачується, 42%" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Переглянуто" })).toBeInTheDocument();
  });

  it("якість і мови невідомі → «невідомо», рік невідомий теж", async () => {
    await open(cardOf({ year: null, releases: [bare()] }));
    expect(screen.getByText("Якість: невідомо")).toBeInTheDocument();
    expect(screen.getByText("Мови аудіо: невідомо")).toBeInTheDocument();
    expect(screen.getByText("Рік: невідомо")).toBeInTheDocument();
  });

  it("постера нема → заглушка «Без постера»", async () => {
    await open(cardOf({ poster: null }));
    expect(screen.getByAltText("Без постера")).toBeInTheDocument();
  });

  it("недоступний TorrServer названо над даними", async () => {
    await open(cardOf({ unavailable: ["torrserver"] }));
    expect(screen.getByText(/TorrServer не відповідає/)).toBeInTheDocument();
  });
});

describe("картка: перемикач роздач", () => {
  const two = () =>
    cardOf({
      releases: [
        full({ id: "n", name: "Рік S02", tracker: "Toloka", hash: "n2", quality: "2160p" }),
        full({ id: "o", name: "Рік S01", tracker: "Rutracker", hash: "o1", quality: "1080p", seeders: 7 }),
      ],
    });

  it("одна роздача → перемикача нема", async () => {
    await open(cardOf());
    expect(screen.queryByRole("group", { name: "Роздача" })).not.toBeInTheDocument();
  });

  it("кілька роздач → перемикач з усіма, вибрана перша", async () => {
    await open(two());
    const group = screen.getByRole("group", { name: "Роздача" });
    expect(within(group).getAllByRole("button").map((b) => b.textContent)).toEqual(["Рік S02", "Рік S01"]);
    expect(within(group).getByRole("button", { name: "Рік S02" })).toHaveAttribute("aria-pressed", "true");
    expect(within(group).getByRole("button", { name: "Рік S01" })).toHaveAttribute("aria-pressed", "false");
  });

  it("вибір іншої роздачі міняє дані файлу й якість у шапці", async () => {
    await open(two());
    expect(row("Трекер")).toHaveTextContent("Toloka");
    expect(screen.getByText("2160p")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Рік S01" }));
    expect(row("Трекер")).toHaveTextContent("Rutracker");
    expect(row("Роздають")).toHaveTextContent("7");
    expect(screen.getByText("1080p")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Рік S01" })).toHaveAttribute("aria-pressed", "true");
  });
});

describe("картка: вкладка «Файл»", () => {
  it("вкладки «Нотатка», «Файл» та «Історія»", async () => {
    await open(cardOf());
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Нотатка", "Файл", "Історія"]);
    expect(screen.getByRole("tab", { name: "Файл" })).toHaveAttribute("aria-selected", "true");
  });

  it("відео, HDR, бітрейт, тривалість і розмір", async () => {
    await open(cardOf());
    expect(row("Відео")).toHaveTextContent("hevc · 3840×2160 · 23,976 к/с");
    expect(row("HDR")).toHaveTextContent("HDR10");
    expect(row("Бітрейт відео")).toHaveTextContent("45 Мбіт/с");
    expect(row("Тривалість")).toHaveTextContent("2:35:00");
    expect(row("Розмір")).toHaveTextContent("54 ГБ");
  });

  it("усі аудіодоріжки, Atmos і DTS:X названо", async () => {
    await open(cardOf());
    const tracks = within(row("Аудіо")).getAllByRole("listitem").map((li) => li.textContent);
    expect(tracks).toEqual([
      "UA · ac3 · 6 кан. · 640 кбіт/с",
      "EN · truehd · 8 кан. · Dolby Atmos",
      "DE · dts · 8 кан. · DTS:X",
    ]);
  });

  it("субтитри списком", async () => {
    await open(cardOf());
    expect(within(row("Субтитри")).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["UA · srt"]);
  });

  it("роздача: назва, трекер, хеш, хто роздає й качає, порада, перевірка", async () => {
    await open(cardOf());
    expect(row("Назва роздачі")).toHaveTextContent("Dune.2021.2160p.UHD.BluRay");
    expect(row("Трекер")).toHaveTextContent("Toloka");
    expect(row("Хеш")).toHaveTextContent("aa11");
    expect(row("Роздають")).toHaveTextContent("12");
    expect(row("Качають")).toHaveTextContent("3");
    expect(row("Порада")).toHaveTextContent("брати");
    expect(row("Перевірка")).toHaveTextContent("файл у порядку");
  });

  it("швидкості, час скачування й ремукс", async () => {
    await open(cardOf());
    expect(row("Пікова швидкість")).toHaveTextContent("41,5 Мбіт/с");
    expect(row("Середня швидкість")).toHaveTextContent("35,2 Мбіт/с");
    expect(row("Скачування тривало")).toHaveTextContent("1:30:00");
    expect(row("Скачування завершено")).toHaveTextContent("так");
    expect(row("Ремукс")).toHaveTextContent("не потрібен");
  });

  it("невідомі дані → «невідомо», а не нуль", async () => {
    await open(cardOf({ releases: [bare()] }));
    for (const label of ["Відео", "HDR", "Бітрейт відео", "Аудіо", "Субтитри", "Тривалість", "Розмір", "Назва роздачі", "Трекер", "Роздають", "Качають", "Порада", "Перевірка", "Пікова швидкість", "Середня швидкість", "Скачування тривало", "Скачування завершено", "Ремукс"]) {
      expect(row(label)).toHaveTextContent(/^невідомо$/);
    }
  });

  it("порожній перелік доріжок → «немає», а не «невідомо»", async () => {
    await open(cardOf({ releases: [full({ subtitles: [], audio: [] })] }));
    expect(row("Субтитри")).toHaveTextContent(/^немає$/);
    expect(row("Аудіо")).toHaveTextContent(/^немає$/);
  });

  it("нуль, який справді виміряно, лишається нулем", async () => {
    await open(cardOf({ releases: [full({ seeders: 0, leechers: 0 })] }));
    expect(row("Роздають")).toHaveTextContent(/^0$/);
    expect(row("Качають")).toHaveTextContent(/^0$/);
  });

  it("скачування не завершено → «ні»", async () => {
    await open(cardOf({ releases: [full({ download_complete: false })] }));
    expect(row("Скачування завершено")).toHaveTextContent("ні");
  });

  it("лише переглянуто: роздач нема → «Роздач немає»", async () => {
    await open(cardOf({ origin: "watched", releases: [], history: [], available: false, watched: true }));
    expect(screen.getByText("Роздач немає")).toBeInTheDocument();
    expect(screen.getByText("Мови аудіо: невідомо")).toBeInTheDocument();
  });
});

describe("картка: вкладка «Історія»", () => {
  it("дата, автор, канал і спосіб кожного додавання, новіші першими як у відповіді", async () => {
    await open(
      cardOf({
        history: [
          { at: "2026-01-03T12:00:00Z", who: "Влад", channel: "board", method: "download" },
          { at: "2026-01-01T12:00:00Z", who: "Олена", channel: "telegram", method: "stream" },
        ],
      }),
    );
    await openTab("Історія");
    const rows = screen.getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    const cells = (r: HTMLElement) => within(r).getAllByRole("cell").map((c) => c.textContent);
    expect(cells(rows[0] as HTMLElement)).toEqual([expect.stringMatching(/^03\.01\.2026 \d\d:\d\d$/), "Влад", "Веб-борда", "Скачування"]);
    expect(cells(rows[1] as HTMLElement)).toEqual([expect.stringMatching(/^01\.01\.2026 \d\d:\d\d$/), "Олена", "Telegram", "Стрім"]);
  });

  it("канал старого запису, якого вже нема (notificator) → «Чат»", async () => {
    await open(cardOf({ history: [{ at: "2026-01-01T12:00:00Z", who: "Олена", channel: "notificator", method: "stream" }] }));
    await openTab("Історія");
    const cells = within(screen.getAllByRole("row")[1] as HTMLElement).getAllByRole("cell").map((c) => c.textContent);
    expect(cells[2]).toBe("Чат");
  });

  it("автор чи канал невідомі → «невідомо»", async () => {
    await open(cardOf({ history: [{ at: "2026-01-01T12:00:00Z", who: null, channel: null, method: "stream" }] }));
    await openTab("Історія");
    const cells = within(screen.getAllByRole("row")[1] as HTMLElement).getAllByRole("cell").map((c) => c.textContent);
    expect(cells.slice(1, 3)).toEqual(["невідомо", "невідомо"]);
  });

  it("додано поза slate → історія каже про це", async () => {
    await open(cardOf({ origin: "outside", history: [] }));
    await openTab("Історія");
    expect(screen.getByText("Додано поза slate: історії додавань нема.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("лише переглянуто → історія каже про це", async () => {
    await open(cardOf({ origin: "watched", releases: [], history: [] }));
    await openTab("Історія");
    expect(screen.getByText("Лише переглянуто: тайтл не додавали через slate.")).toBeInTheDocument();
  });
});
