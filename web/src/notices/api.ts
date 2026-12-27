// Дзвіночок: GET /board/notifications (сповіщення за 30 днів і скільки з них нових), POST …/read (усе прочитано),
// DELETE …/<id> (прибрати одне). Прочитане спільне для всіх: акаунтів нема.
export type NoticeKind = "downloaded" | "found" | "episodes" | "remux" | "decided" | "add_failed" | "search_ready" | "download_failed";
export type NoticeLink = { kind: "title" | "search" | "wait"; id: string };
export type Notice = {
  id: string;
  kind: NoticeKind;
  title: string;
  text: string;
  at: string;
  unread: boolean;
  link: NoticeLink | null;
};
export type NoticeList = { unread: number; items: Notice[] };

export async function loadNotices(signal: AbortSignal): Promise<NoticeList> {
  const response = await fetch("/board/notifications", { signal, headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`API відповів ${String(response.status)}`);
  const body = (await response.json()) as Partial<NoticeList> | null;
  return { unread: body?.unread ?? 0, items: Array.isArray(body?.items) ? body.items : [] };
}

export async function readNotices(): Promise<void> {
  const response = await fetch("/board/notifications/read", { method: "POST" });
  if (!response.ok) throw new Error(`API відповів ${String(response.status)}`);
}

export async function dismissNotice(id: string): Promise<void> {
  const response = await fetch(`/board/notifications/${id}`, { method: "DELETE" });
  if (!response.ok && response.status !== 404) throw new Error(`API відповів ${String(response.status)}`);
}

// Куди веде сповіщення.
export function pathOf(link: NoticeLink): string {
  if (link.kind === "wait") return "/wait";
  return `/${link.kind}/${link.id}`;
}

export const KIND_LABEL: Record<NoticeKind, string> = {
  downloaded: "Скачано",
  found: "Знайшлося",
  episodes: "Нові серії",
  remux: "Ремукс",
  decided: "Виріши за мене",
  add_failed: "Не вдалося додати",
  download_failed: "Скачування зупинилось",
  search_ready: "Пошук готовий",
};
