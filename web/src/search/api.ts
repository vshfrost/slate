import type { Action, RowResult, SearchView, WaitProposal, WaitResult, Work } from "./types";

// Помилка API slate: `code` і `message` з єдиного тіла помилок.
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

const FAILED = "Не вдалося виконати. Спробуй ще раз.";

// Тіло відповіді з помилкою — у `ApiError` (текст slate або загальний).
export async function failure(response: Response): Promise<ApiError> {
  const error = (await response.json().catch(() => ({}))) as { code?: string; message?: string };
  return new ApiError(response.status, error.code ?? "", error.message ?? FAILED);
}

export async function call<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    method,
    signal,
    headers: { Accept: "application/json", ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as T;
}

const base = (id: string) => `/board/searches/${encodeURIComponent(id)}`;

export async function startSearch(query: string): Promise<string> {
  return (await call<{ id: string }>("POST", "/board/searches", { query })).id;
}

// `null` — такого пошуку нема (або його вже прибрано).
export async function loadSearch(id: string, signal: AbortSignal): Promise<SearchView | null> {
  try {
    return await call<SearchView>("GET", base(id), undefined, signal);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

// `replaceConfirmed` — людина погодилась, що стрім видалить скачану версію; без нього сервер не шле його в тілі.
export function addRow(id: string, n: number, action: Action, confirmed: boolean, replaceConfirmed = false): Promise<RowResult> {
  return call("POST", `${base(id)}/rows/${String(n)}`, { action, confirmed, ...(replaceConfirmed ? { replace_confirmed: true } : {}) });
}

export function loadProposal(id: string): Promise<WaitProposal> {
  return call("GET", `${base(id)}/wait`);
}

export function confirmWork(id: string, work: Work): Promise<WaitResult> {
  return call("POST", `${base(id)}/wait`, { tmdb_id: work.tmdb_id, kind: work.kind });
}
