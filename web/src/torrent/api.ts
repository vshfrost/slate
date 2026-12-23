import { call, failure } from "../search/api";
import type { Action, TorrentView, TorrentWork } from "./types";

const base = (id: string) => `/torrent-files/${encodeURIComponent(id)}`;

// Тіло — самі байти файлу (до 10 МБ).
export async function uploadTorrent(file: File): Promise<TorrentView> {
  const response = await fetch("/torrent-files", { method: "POST", headers: { Accept: "application/json" }, body: file });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as TorrentView;
}

export const loadTorrent = (id: string, signal: AbortSignal) => call<TorrentView>("GET", base(id), undefined, signal);

export const findWorks = (id: string, query: string) => call<TorrentWork[]>("GET", `${base(id)}/works?query=${encodeURIComponent(query)}`);

export const pickWork = (id: string, work: TorrentWork) => call<TorrentView>("PUT", `${base(id)}/work`, { tmdb_id: work.tmdb_id, kind: work.kind });

export const choose = (id: string, action: Action) => call<TorrentView>("POST", `${base(id)}/choice`, { action });
