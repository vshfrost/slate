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
};
export type WallPage = { items: WallItem[]; total: number; unavailable: string[] };

export const WALL_PART = 48;

export async function loadWall(offset: number, signal: AbortSignal): Promise<WallPage | null> {
  const query = `limit=${String(WALL_PART)}&offset=${String(offset)}`;
  const response = await fetch(`/board/titles?${query}`, { signal, headers: { Accept: "application/json" } });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`API відповів ${String(response.status)}`);
  const page = (await response.json()) as Partial<WallPage> | null;
  // Порожня відповідь (`[]`, `{}`, `null`) — як і скрізь на борді, «Тут поки нічого немає».
  if (!Array.isArray(page?.items)) return null;
  return page as WallPage;
}
