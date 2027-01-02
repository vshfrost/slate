// Акаунти: чиї перегляди. Поки акаунт один, «Спільний», його створює сервер.
export type Viewer = { id: string; name: string };

export async function loadViewers(signal: AbortSignal): Promise<Viewer[]> {
  const response = await fetch("/board/viewers", { headers: { Accept: "application/json" }, signal });
  if (!response.ok) throw new Error(`API відповів ${String(response.status)}`);
  return ((await response.json()) as { items: Viewer[] }).items;
}
