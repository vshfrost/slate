import { describe, expect, it } from "vitest";

import { appliedCount, isNarrowed, NO_FILTERS, resetFilters, wallQuery } from "../../src/wallFilters";

describe("параметри запиту", () => {
  it("нічого не вибрано → лише порядок, названий явно", () => {
    expect(wallQuery(NO_FILTERS).toString()).toBe("sort=relevance");
  });

  it("«Не переглянуті» → quick=unwatched", () => {
    expect(wallQuery({ ...NO_FILTERS, quick: "unwatched" }).get("quick")).toBe("unwatched");
  });

  it("«Нові серії» → quick=new_episodes", () => {
    expect(wallQuery({ ...NO_FILTERS, quick: "new_episodes" }).get("quick")).toBe("new_episodes");
  });

  it("«Усі» → параметра quick нема", () => {
    expect(wallQuery(NO_FILTERS).has("quick")).toBe(false);
  });

  it("тип, рік виходу й доступність → kind, period, availability", () => {
    const query = wallQuery({ ...NO_FILTERS, kind: "tv", period: "2010s", availability: "ready" });
    expect(Object.fromEntries(query)).toEqual({ kind: "tv", period: "2010s", availability: "ready", sort: "relevance" });
  });

  it("жанр → genre з точною назвою", () => {
    expect(wallQuery({ ...NO_FILTERS, genre: "Science Fiction" }).get("genre")).toBe("Science Fiction");
  });

  it("жанру нема → параметра genre нема", () => {
    expect(wallQuery(NO_FILTERS).has("genre")).toBe(false);
  });

  it("порядок «Назва» → sort=title", () => {
    expect(wallQuery({ ...NO_FILTERS, sort: "title" }).get("sort")).toBe("title");
  });
});

describe("кількість застосованих", () => {
  it("жанр рахується: тип, рік, доступність і жанр → 4", () => {
    expect(appliedCount({ ...NO_FILTERS, kind: "tv", period: "2010s", availability: "ready", genre: "Drama" })).toBe(4);
  });

  it("нічого не вибрано → 0", () => {
    expect(appliedCount(NO_FILTERS)).toBe(0);
  });

  it("тип, рік і доступність → 3", () => {
    expect(appliedCount({ ...NO_FILTERS, kind: "movie", period: "before2000", availability: "problem" })).toBe(3);
  });

  it("швидкий фільтр і порядок не рахуються", () => {
    expect(appliedCount({ ...NO_FILTERS, quick: "unwatched", sort: "year" })).toBe(0);
  });
});

describe("звужений список", () => {
  it("початковий стан → ні", () => {
    expect(isNarrowed(NO_FILTERS)).toBe(false);
  });

  it("швидкий фільтр → так", () => {
    expect(isNarrowed({ ...NO_FILTERS, quick: "new_episodes" })).toBe(true);
  });

  it("лише порядок змінено → ні", () => {
    expect(isNarrowed({ ...NO_FILTERS, sort: "added" })).toBe(false);
  });

  it("жанр → так", () => {
    expect(isNarrowed({ ...NO_FILTERS, genre: "Comedy" })).toBe(true);
  });

  it("рік виходу → так", () => {
    expect(isNarrowed({ ...NO_FILTERS, period: "2000s" })).toBe(true);
  });
});

describe("скинути", () => {
  it("прибирає швидкий фільтр, тип, рік, доступність і жанр, порядок лишає", () => {
    const all = { quick: "unwatched", kind: "tv", period: "from2020", availability: "ready", genre: "Drama", sort: "title" } as const;
    expect(resetFilters(all)).toEqual({ ...NO_FILTERS, sort: "title" });
  });
});
