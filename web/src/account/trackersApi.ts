// Трекери Prowlarr на борді (docs/new-ui/api.md#трекери): `GET /board/trackers` і `POST /board/trackers/<id>/test`.
export type Privacy = "public" | "semi_private" | "private";

export type TrackerRow = { id: number; name: string; privacy: Privacy; enabled: boolean; problem: string | null };

// `error` — перевірка не відбулася: сервер відмовив чи мережа обірвалася. Решта — відповідь сервера.
export type CheckResult = { status: "ok" | "failed" | "timeout" | "gone" | "off" | "error"; reason: string };

export const RUNNING = "Перевірка вже йде. Спробуйте за хвилину.";
export const PROWLARR_DOWN = "Prowlarr не відповідає.";
export const NOT_CHECKED = "Не вдалося перевірити. Спробуйте ще раз.";

// `null` — Prowlarr мовчить; збій запиту — виняток.
export async function loadTrackers(): Promise<TrackerRow[] | null> {
  const response = await fetch("/board/trackers");
  if (!response.ok) throw new Error(String(response.status));
  return ((await response.json()) as { items: TrackerRow[] | null }).items;
}

async function refusal(response: Response): Promise<CheckResult> {
  let code: unknown;
  try {
    code = ((await response.json()) as { code?: unknown }).code;
  } catch {
    code = undefined;
  }
  if (response.status === 409 && code === "test_running") return { status: "error", reason: RUNNING };
  if (response.status === 503) return { status: "error", reason: PROWLARR_DOWN };
  return { status: "error", reason: NOT_CHECKED };
}

// Не кидає: кожен збій стає відповіддю `error`, щоб перевірка всіх ішла далі.
export async function testTracker(id: number): Promise<CheckResult> {
  try {
    const response = await fetch(`/board/trackers/${String(id)}/test`, { method: "POST" });
    if (!response.ok) return await refusal(response);
    return (await response.json()) as CheckResult;
  } catch {
    return { status: "error", reason: NOT_CHECKED };
  }
}
