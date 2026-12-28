// Відповіді API листа очікування з борди (app/infrastructure/http/board_waitlist.py).
export type WaitItem = {
  id: string;
  title: string;
  year: number | null;
  season: number | null;
  kind: "movie" | "tv";
  poster: string | null;
  added_at: string;
  // «found» — уже є роздачі, людина ще не вирішила: такий запис показує стіна, а не розділ листа.
  state: "waiting" | "found";
};

export type WaitWork = { tmdb_id: number; kind: "movie" | "tv"; title: string; year: number | null; poster: string | null };

export type Proposal =
  | { status: "confirm"; work: WaitWork; season: number | null }
  | { status: "choose"; options: WaitWork[] }
  | { status: "unknown" | "catalog_down"; message: string };

export type AddResult = { status: "added" | "already" | "catalog_down"; message: string | null };
