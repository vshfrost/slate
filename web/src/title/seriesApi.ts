import { call, failure } from "../search/api";

const release = (hash: string) => `/board/releases/${encodeURIComponent(hash)}`;

// Вмикає чи вимикає стеження за сезоном роздачі (204). Відмова — помилка slate з текстом причини.
export async function setWatching(hash: string, on: boolean): Promise<void> {
  const response = await fetch(`${release(hash)}/${on ? "watch" : "unwatch"}`, { method: "POST", headers: { Accept: "application/json" } });
  if (!response.ok) throw await failure(response);
}

// Коли кабінет називає наступну перевірку серіалів; без відповіді — `null`.
export async function loadSeriesCheck(signal: AbortSignal): Promise<string | null> {
  const body = await call<{ next_checks?: { series?: string } } | null>("GET", "/board/account", undefined, signal);
  return body?.next_checks?.series ?? null;
}
