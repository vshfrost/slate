import { call, failure } from "../search/api";
import type { AddResult, Proposal, WaitItem, WaitWork } from "./types";

const base = "/board/waitlist";
const entry = (id: string) => `${base}/${encodeURIComponent(id)}`;

export async function loadWaitlist(signal: AbortSignal): Promise<WaitItem[]> {
  const body = await call<{ items?: WaitItem[] } | null>("GET", base, undefined, signal);
  // Сервер віддає всі записи зі станом; розділ листа показує лише те, чого ще чекаємо (знайдене лежить на стіні).
  return Array.isArray(body?.items) ? body.items.filter((item) => item.state !== "found") : [];
}

export function loadProposal(query: string): Promise<Proposal> {
  return call("GET", `${base}/proposal?query=${encodeURIComponent(query)}`);
}

export function addWork(query: string, work: WaitWork): Promise<AddResult> {
  return call("POST", base, { query, tmdb_id: work.tmdb_id, kind: work.kind });
}

// Дії без тіла відповіді (204): помилка — тіло slate з `errors.py`.
async function send(method: string, path: string, body?: unknown): Promise<void> {
  const response = await fetch(path, {
    method,
    headers: { Accept: "application/json", ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw await failure(response);
}

export const removeEntry = (id: string) => send("DELETE", entry(id));

// «Ще чекаємо» зі знайденого: запис знову лежить у листі.
export const keepWaiting = (id: string) => send("POST", `${entry(id)}/keep`);

// «Стрімити» чи «Скачати» для роздачі зі знайденого; запис прибере задача, коли вдасться.
export const orderRow = (id: string, number: number, action: "stream" | "download") =>
  send("POST", `${entry(id)}/rows/${String(number)}`, { action });
