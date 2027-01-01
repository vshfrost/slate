// Швидкі фільтри, фільтри й порядок колекції: що вибрано й які параметри іде в `GET /board/titles`.
export type Quick = "all" | "unwatched" | "new_episodes";
export type Kind = "movie" | "tv";
export type Period = "from2020" | "2010s" | "2000s" | "before2000";
export type Availability = "ready" | "downloading" | "problem" | "unavailable";
export type Sort = "relevance" | "added" | "title" | "year" | "last_played";

export type Filters = { quick: Quick; kind: Kind | null; period: Period | null; availability: Availability | null; sort: Sort };

export const NO_FILTERS: Filters = { quick: "all", kind: null, period: null, availability: null, sort: "relevance" };

const notReady = (filters: Filters): never => {
  throw new Error(`not implemented: ${filters.sort}`);
};

// Параметри запиту (без `limit` і `offset`); порядок завжди названо явно.
export function wallQuery(filters: Filters): URLSearchParams {
  return notReady(filters);
}

// Скільки фільтрів із рядка «Фільтри» застосовано: швидкий фільтр і порядок не рахуються.
export function appliedCount(filters: Filters): number {
  return notReady(filters);
}

// Чи звужено список: швидким фільтром чи рядком «Фільтри».
export function isNarrowed(filters: Filters): boolean {
  return notReady(filters);
}

// «Скинути»: швидкий фільтр і рядок «Фільтри» — як на початку; порядок лишається.
export function resetFilters(filters: Filters): Filters {
  return notReady(filters);
}
