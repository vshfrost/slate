// Швидкі фільтри, фільтри й порядок колекції: що вибрано й які параметри іде в `GET /board/titles`.
export type Quick = "all" | "unwatched" | "new_episodes";
export type Kind = "movie" | "tv";
export type Period = "from2020" | "2010s" | "2000s" | "before2000";
export type Availability = "ready" | "downloading" | "problem" | "unavailable";
export type Sort = "relevance" | "added" | "title" | "year" | "last_played";

export type Filters = { quick: Quick; kind: Kind | null; period: Period | null; availability: Availability | null; genre: string | null; sort: Sort };

export const NO_FILTERS: Filters = { quick: "all", kind: null, period: null, availability: null, genre: null, sort: "relevance" };

// Параметри запиту (без `limit` і `offset`); порядок завжди названо явно.
export function wallQuery(filters: Filters): URLSearchParams {
  const query = new URLSearchParams();
  if (filters.quick !== "all") query.set("quick", filters.quick);
  if (filters.kind !== null) query.set("kind", filters.kind);
  if (filters.period !== null) query.set("period", filters.period);
  if (filters.availability !== null) query.set("availability", filters.availability);
  if (filters.genre !== null) query.set("genre", filters.genre);
  query.set("sort", filters.sort);
  return query;
}

// Скільки фільтрів із рядка «Фільтри» застосовано: швидкий фільтр і порядок не рахуються.
export function appliedCount(filters: Filters): number {
  return [filters.kind, filters.period, filters.availability, filters.genre].filter((value) => value !== null).length;
}

// Чи звужено список: швидким фільтром чи рядком «Фільтри».
export function isNarrowed(filters: Filters): boolean {
  return filters.quick !== "all" || appliedCount(filters) > 0;
}

// «Скинути»: швидкий фільтр і рядок «Фільтри» — як на початку; порядок лишається.
export function resetFilters(filters: Filters): Filters {
  return { ...NO_FILTERS, sort: filters.sort };
}

export const QUICKS: [Quick, string][] = [["all", "Усі"], ["unwatched", "Не переглянуті"], ["new_episodes", "Нові серії"]];
export const KINDS: [Kind, string][] = [["movie", "Фільм"], ["tv", "Серіал"]];
export const PERIODS: [Period, string][] = [["from2020", "Від 2020"], ["2010s", "2010-ті"], ["2000s", "2000-ні"], ["before2000", "До 2000"]];
export const AVAILABILITIES: [Availability, string][] = [["ready", "Готові до перегляду"], ["downloading", "Завантажуються"], ["problem", "Помилки"], ["unavailable", "Недоступні"]];
export const SORTS: [Sort, string][] = [["relevance", "Спочатку важливе"], ["added", "Дата додавання"], ["title", "Назва"], ["year", "Рік виходу"], ["last_played", "Останній перегляд"]];
