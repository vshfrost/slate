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
