import { describe, expect, it } from "vitest";

import { legendOf, parseSeasonNumber, rangeIndexOf, seasonRanges } from "../../src/ui/seasonGrid";

const upTo = (count: number) => Array.from({ length: count }, (_, index) => index + 1);

describe("діапазони сезонів", () => {
  it("сезони 1 і 40 — перший діапазон, 41 — другий", () => {
    expect([rangeIndexOf(1), rangeIndexOf(40), rangeIndexOf(41), rangeIndexOf(145)]).toEqual([0, 0, 1, 3]);
  });

  it("до 40 сезонів діапазонів нема", () => {
    expect(seasonRanges(upTo(1))).toEqual([]);
    expect(seasonRanges(upTo(37))).toEqual([]);
    expect(seasonRanges(upTo(40))).toEqual([]);
  });

  it("145 сезонів → 1–40, 41–80, 81–120, 121–145", () => {
    expect(seasonRanges(upTo(145)).map((range) => range.label)).toEqual(["1–40", "41–80", "81–120", "121–145"]);
  });

  it("41 сезон → 1–40 і 41–41", () => {
    expect(seasonRanges(upTo(41)).map((range) => range.label)).toEqual(["1–40", "41–41"]);
  });

  it("сезони 1–41 і 90 → 1–40, 41–80 і 81–90", () => {
    expect(seasonRanges([...upTo(41), 90]).map((range) => range.label)).toEqual(["1–40", "41–80", "81–90"]);
  });

  it("діапазон без сезонів пропущено: 1–41 і 130 → 1–40, 41–80 і 121–130", () => {
    expect(seasonRanges([...upTo(41), 130]).map((range) => range.label)).toEqual(["1–40", "41–80", "121–130"]);
  });
});

describe("номер сезону в полі", () => {
  const all = upTo(145);

  it("«5» і « 67 » → сезони 5 і 67", () => {
    expect(parseSeasonNumber("5", all)).toEqual({ ok: true, season: 5 });
    expect(parseSeasonNumber(" 67 ", all)).toEqual({ ok: true, season: 67 });
  });

  it("межі 1 і 145 дозволені", () => {
    expect(parseSeasonNumber("1", all)).toEqual({ ok: true, season: 1 });
    expect(parseSeasonNumber("145", all)).toEqual({ ok: true, season: 145 });
  });

  for (const text of ["0", "146", "1.5", "abc", "", "  ", "-3", "1e2", "12a"]) {
    it(`«${text}» → пояснення з діапазоном «від 1 до 145»`, () => {
      expect(parseSeasonNumber(text, all)).toEqual({ ok: false, message: "Введи номер сезону від 1 до 145" });
    });
  }

  it("номер у межах, але сезону нема в списку → «Сезону 2 немає в колекції»", () => {
    expect(parseSeasonNumber("2", [1, 3, 4])).toEqual({ ok: false, message: "Сезону 2 немає в колекції" });
  });
});

describe("легенда позначок", () => {
  it("нічого не позначено → легенди нема", () => {
    expect(legendOf({})).toEqual([]);
    expect(legendOf({ 1: [], 2: [] })).toEqual([]);
  });

  it("лише використані, у порядку: колекція, нові серії, переглянуто, дивлюся, автопошук, ще не вийшов", () => {
    expect(legendOf({ 1: ["upcoming", "auto"], 2: ["watching", "new"], 3: ["watched", "collection"] })).toEqual([
      "collection", "new", "watched", "watching", "auto", "upcoming",
    ]);
  });

  it("позначка, що повторюється, — один раз", () => {
    expect(legendOf({ 1: ["new"], 2: ["new", "collection"] })).toEqual(["collection", "new"]);
  });
});
