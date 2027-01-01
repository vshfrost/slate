import { describe, expect, it } from "vitest";

import type { WallItem } from "../../src/api";
import { titlesCount, wallCaption, wallStatus } from "../../src/wallStatus";

const item = (patch: Partial<WallItem> = {}): WallItem => ({
  id: "w1",
  title: "Дюна",
  year: 2021,
  poster: null,
  available: true,
  downloading: null,
  watched: false,
  found: false,
  wishlist: false,
  unopened: false,
  new_episodes: false,
  problem: null,
  ...patch,
});

const problem = { kind: "error", reason: "qBittorrent: помилка" } as const;

describe("напис стану тайтла", () => {
  it.each([
    ["скачується 62 % → «Завантажено 62%»", { downloading: 62 }, "Завантажено 62%"],
    ["відсоток округлюється: 61,6 → 62", { downloading: 61.6 }, "Завантажено 62%"],
    ["помилка → «Збій завантаження»", { problem }, "Збій завантаження"],
    ["нові серії → «Нові серії»", { new_episodes: true }, "Нові серії"],
    ["ще не відкрито → «Нове»", { unopened: true }, "Нове"],
    ["переглянуто → «Переглянуто»", { watched: true }, "Переглянуто"],
    ["нема роздачі, нічого іншого → «Недоступно»", { available: false }, "Недоступно"],
  ] as const)("%s", (_name, patch, text) => {
    expect(wallStatus(item(patch))?.text).toBe(text);
  });

  it("доступний тайтл без жодного стану → напису нема", () => {
    expect(wallStatus(item())).toBeNull();
  });

  it("знайдене, що чекає рішення, своїм написом не позначається, навіть без роздачі", () => {
    expect(wallStatus(item({ available: false, found: true }))).toBeNull();
  });
});

describe("кілька станів разом → один головний", () => {
  const all = { available: false, downloading: 30, problem, new_episodes: true, unopened: true, watched: true };

  it("збій над усім", () => {
    expect(wallStatus(item(all))?.text).toBe("Збій завантаження");
  });

  it("завантаження над новими серіями, «Новим», «Переглянуто» й «Недоступно»", () => {
    expect(wallStatus(item({ ...all, problem: null }))?.text).toBe("Завантажено 30%");
  });

  it("нові серії над «Новим», «Переглянуто» й «Недоступно»", () => {
    expect(wallStatus(item({ ...all, problem: null, downloading: null }))?.text).toBe("Нові серії");
  });

  it("«Нове» над «Переглянуто» й «Недоступно»", () => {
    expect(wallStatus(item({ ...all, problem: null, downloading: null, new_episodes: false }))?.text).toBe("Нове");
  });

  it("«Переглянуто» над «Недоступно»", () => {
    expect(wallStatus(item({ ...all, problem: null, downloading: null, new_episodes: false, unopened: false }))?.text).toBe("Переглянуто");
  });
});

describe("підпис і лічильник", () => {
  it("рік і тип через крапку; чого нема — не показуємо", () => {
    expect(wallCaption(item({ year: 2021, kind: "movie" }))).toBe("2021 · Фільм");
    expect(wallCaption(item({ year: 2020, kind: "tv" }))).toBe("2020 · Серіал");
    expect(wallCaption(item({ year: 2021, kind: null }))).toBe("2021");
    expect(wallCaption(item({ year: null, kind: "movie" }))).toBe("Фільм");
    expect(wallCaption(item({ year: null }))).toBe("");
  });

  it.each([[0, "0 тайтлів"], [1, "1 тайтл"], [2, "2 тайтли"], [5, "5 тайтлів"], [11, "11 тайтлів"], [14, "14 тайтлів"], [21, "21 тайтл"], [102, "102 тайтли"]] as const)("%i → «%s»", (count, text) => {
    expect(titlesCount(count)).toBe(text);
  });
});
