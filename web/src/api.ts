// Борда читає дані з API slate за тією ж адресою, що й сама. Станів три:
// «немає даних» (404 або порожньо), «готово» і помилка (мережа чи відповідь не 2xx).
export type Loaded = { kind: "empty" } | { kind: "ready"; data: unknown };

export async function loadSection(path: string, signal: AbortSignal): Promise<Loaded> {
  const response = await fetch(path, { signal, headers: { Accept: "application/json" } });
  if (response.status === 404) return { kind: "empty" };
  if (!response.ok) throw new Error(`API відповів ${String(response.status)}`);
  const data: unknown = await response.json();
  return isEmpty(data) ? { kind: "empty" } : { kind: "ready", data };
}

function isEmpty(data: unknown): boolean {
  if (data === null || data === undefined) return true;
  if (Array.isArray(data)) return data.length === 0;
  if (typeof data === "object") return Object.keys(data).length === 0;
  return false;
}

// Стіна тайтлів: GET /board/titles частинами. `null` — API каже, що даних нема (404).
export type WallItem = {
  id: string;
  title: string;
  year: number | null;
  poster: string | null;
  available: boolean;
  downloading: number | null;
  watched: boolean;
  found: boolean; // знайшлося з листа очікування й чекає рішення
  wishlist: boolean; // додано з листа очікування
  unopened: boolean; // ще не відкрито картку: крапка нового
  new_episodes: boolean; // стежимо за роздачею, і в ній є нові непереглянуті серії
  problem: WallProblem | null; // помилка додавання чи скачування
};
export type WallProblem = { kind: "error" | "missing" | "stalled"; reason: string };
export type WallPage = { items: WallItem[]; total: number; unavailable: string[] };

export const WALL_PART = 24;

// Що звужує стіну: слова пошуку й один із п'яти фільтрів (`all` — «Усе додане», окремо не просять).
export type FilterCode = "tv" | "all" | "series" | "watched" | "downloading";
export type Narrow = { q: string; filter: FilterCode };
export const NOT_NARROWED: Narrow = { q: "", filter: "all" };

export async function loadWall(offset: number, signal: AbortSignal, limit: number = WALL_PART, narrow: Narrow = NOT_NARROWED): Promise<WallPage | null> {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (narrow.q !== "") params.set("q", narrow.q);
  if (narrow.filter !== "all") params.set("filter", narrow.filter);
  const response = await fetch(`/board/titles?${params.toString()}`, { signal, headers: { Accept: "application/json" } });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`API відповів ${String(response.status)}`);
  const page = (await response.json()) as Partial<WallPage> | null;
  // Порожня відповідь (`[]`, `{}`, `null`) — як і скрізь на борді, «Тут поки нічого немає».
  if (!Array.isArray(page?.items)) return null;
  return page as WallPage;
}

export const WALL_REFRESH_PART = 200; // не більше за `MAX_LIMIT` сервера

// Перечитує вже підвантажену стіну (від початку, `count` тайтлів) частинами, які сервер приймає.
export async function reloadWall(count: number, signal: AbortSignal, narrow: Narrow = NOT_NARROWED): Promise<WallPage | null> {
  let whole: WallPage | null = null;
  while (whole === null || whole.items.length < count) {
    const offset = whole?.items.length ?? 0;
    const part = await loadWall(offset, signal, Math.min(WALL_REFRESH_PART, count - offset), narrow);
    if (part === null) return whole;
    if (part.items.length === 0) return whole ?? part; // тайтлів поменшало: лишаємо те, що є (чи порожню стіну)
    whole = whole === null ? part : { ...part, items: [...whole.items, ...part.items] };
  }
  return whole;
}
