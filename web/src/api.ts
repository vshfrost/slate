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
  kind?: "movie" | "tv" | null; // тип: сервер віддає його з SL-232; нема чи `null` → тип не показуємо
};
export type WallProblem = { kind: "error" | "missing" | "stalled"; reason: string };
export type WallPage = { items: WallItem[]; total: number; unavailable: string[] };

export const WALL_PART = 24;

// Основні жанри колекції за абеткою: `GET /board/genres`. Збій — виняток.
export async function loadGenres(signal: AbortSignal): Promise<string[]> {
  const response = await fetch("/board/genres", { signal, headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`API відповів ${String(response.status)}`);
  const body = (await response.json()) as { items?: unknown } | null;
  return Array.isArray(body?.items) ? body.items.filter((name): name is string => typeof name === "string") : [];
}

// `query` — фільтри й порядок (`wallFilters.ts`); `limit` і `offset` додаються тут.
export async function loadWall(offset: number, signal: AbortSignal, limit: number = WALL_PART, query: URLSearchParams = new URLSearchParams()): Promise<WallPage | null> {
  const params = new URLSearchParams(query);
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  const response = await fetch(`/board/titles?${params.toString()}`, { signal, headers: { Accept: "application/json" } });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`API відповів ${String(response.status)}`);
  const page = (await response.json()) as Partial<WallPage> | null;
  // Порожня відповідь (`[]`, `{}`, `null`) — як і скрізь на борді, «Тут поки нічого немає».
  if (!Array.isArray(page?.items)) return null;
  return page as WallPage;
}

// Порції стіни від `offset`: щонайменше одна, а далі — доки зсув не дійде до `until` (повернення в колекцію).
// `end` — зсув наступної порції. Збій не першої порції лишає вже отримане (`failed`).
export async function loadWallParts(offset: number, until: number, signal: AbortSignal, query?: URLSearchParams): Promise<{ page: WallPage; end: number; failed: boolean } | null> {
  let page = await loadWall(offset, signal, WALL_PART, query);
  if (page === null) return null;
  let end = offset + page.items.length;
  while (end < Math.min(until, page.total)) {
    let part: WallPage | null;
    try {
      part = await loadWall(end, signal, WALL_PART, query);
    } catch (error) {
      if (signal.aborted) throw error;
      return { page, end, failed: true };
    }
    if (part === null || part.items.length === 0) break;
    end += part.items.length;
    page = { ...part, items: [...page.items, ...part.items] };
  }
  return { page, end, failed: false };
}

export const WALL_REFRESH_PART = 200; // не більше за `MAX_LIMIT` сервера

// Перечитує вже підвантажену стіну (від початку, `count` тайтлів) частинами, які сервер приймає.
export async function reloadWall(count: number, signal: AbortSignal, query?: URLSearchParams): Promise<WallPage | null> {
  let whole: WallPage | null = null;
  while (whole === null || whole.items.length < count) {
    const offset = whole?.items.length ?? 0;
    const part = await loadWall(offset, signal, Math.min(WALL_REFRESH_PART, count - offset), query);
    if (part === null) return whole;
    if (part.items.length === 0) return whole ?? part; // тайтлів поменшало: лишаємо те, що є (чи порожню стіну)
    whole = whole === null ? part : { ...part, items: [...whole.items, ...part.items] };
  }
  return whole;
}
