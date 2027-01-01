import { describe, expect, it } from "vitest";

import { seasonMarks, type Season } from "../../src/title/seasons";
import type { PlayGroup, Release, SeriesState, TitleCard } from "../../src/title/types";

const release = (series: Partial<SeriesState>): Release => ({ series: { season: 1, have: 5, total: 10, new: 0, stale: false, watching: false, can_watch: true, reason: null, paused: false, ...series } }) as unknown as Release;
const seasonOf = (number: number, series: Partial<SeriesState> = {}): Season => ({ number, release: release({ season: number, ...series }) });
const views = (...watched: [season: number, episode: number][]): PlayGroup[] => [
  { version: null, views: watched.map(([season, episode]) => ({ at: "2026-03-02T12:00:00Z", season, episode })) },
];
const card = (patch: Partial<Pick<TitleCard, "plays" | "last_played" | "waits">> = {}) => ({ plays: [], last_played: null, ...patch });

describe("позначки сезонів картки", () => {
  it("кожен сезон колекції має позначку «у колекції»", () => {
    expect(seasonMarks(card(), [seasonOf(1), seasonOf(2)])).toEqual({ 1: ["collection"], 2: ["collection"] });
  });

  it("нові серії → «нові серії»", () => {
    expect(seasonMarks(card(), [seasonOf(1, { new: 2 }), seasonOf(2)])[1]).toEqual(["collection", "new"]);
  });

  it("дивилися останню серію сезону → «переглянуто»", () => {
    const marks = seasonMarks(card({ plays: views([1, 3], [1, 10]) }), [seasonOf(1), seasonOf(2)]);
    expect(marks[1]).toEqual(["collection", "watched"]);
    expect(marks[2]).toEqual(["collection"]);
  });

  it("кількість серій невідома → «переглянуто» не ставимо", () => {
    expect(seasonMarks(card({ plays: views([1, 10]) }), [seasonOf(1, { total: null })])[1]).toEqual(["collection"]);
  });

  it("останній перегляд у сезоні, що не дивлений до кінця → «дивлюся»", () => {
    const marks = seasonMarks(card({ last_played: { at: "2026-03-02T12:00:00Z", season: 2, episode: 4 }, plays: views([2, 4]) }), [seasonOf(1), seasonOf(2)]);
    expect(marks[2]).toEqual(["collection", "watching"]);
    expect(marks[1]).toEqual(["collection"]);
  });

  it("сезон, який додивлено, не «дивлюся», а «переглянуто»", () => {
    const marks = seasonMarks(card({ last_played: { at: "2026-03-02T12:00:00Z", season: 1, episode: 10 }, plays: views([1, 10]) }), [seasonOf(1)]);
    expect(marks[1]).toEqual(["collection", "watched"]);
  });

  it("запис автопошуку на сезон → «автопошук»; сервер записів не дав → без нього", () => {
    expect(seasonMarks(card({ waits: [{ id: "w1", season: 2 }] }), [seasonOf(1), seasonOf(2)])[2]).toEqual(["collection", "auto"]);
    expect(seasonMarks(card(), [seasonOf(2)])[2]).toEqual(["collection"]);
  });
});
