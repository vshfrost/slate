import { describe, expect, it } from "vitest";

import type { WallItem } from "../../src/api";
import { wallStatus } from "../../src/wallStatus";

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
