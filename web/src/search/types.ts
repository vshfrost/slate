// Відповіді API пошуку з борди (app/infrastructure/http/board_searches.py). Лінків роздач у них нема.
export type Action = "stream" | "download";

export type Row = {
  n: number;
  mark: Action | null;
  quality: string;
  source: string;
  badge: string | null;
  best_download: boolean;
  action: Action;
  reason: string;
  warning: string | null;
  have_mbps: number | null;
  need_mbps: number | null;
  size: number;
  added: string | null;
  title: string | null;
  checked: boolean;
  ua: boolean;
};

export type Group = { heading: string; rows: Row[]; space_line?: string | null };

export type Status = "searching" | "checking" | "ready" | "failed" | "expired";

export type Kind = "movie" | "tv";

// Тайтл каталогу: `GET /board/catalog?query=` (app/application/board/catalog_search.py).
export type CatalogTitle = {
  tmdb_id: number;
  kind: Kind;
  title: string;
  year: number | null;
  poster: string | null;
  in_collection: boolean;
  in_waitlist: boolean;
  season: number | null; // сезон серіалу окремим тайтлом; null — фільм чи серіал цілком
  upcoming: boolean; // сезон ще не вийшов
  expandable: boolean; // серіал, сезони якого ще не питали: вибір покаже їх
};

export type SearchView = {
  id: string;
  query: string;
  title: string;
  year: number | null;
  poster: string | null;
  chosen: boolean; // тайтл вибрала людина, а не вгадав пошук за текстом
  tmdb_id: number | null;
  kind: Kind | null;
  season: number | null; // сезон вибраного серіалу; null — фільм, пошук за текстом чи воркер ще не визначив
  space_left: number | null; // байтів, скільки ще вміщається; null — не рахували
  status: Status;
  checked: number;
  total: number;
  message: string | null;
  notes: string[];
  on_tv: { hint: string } | null;
  groups: Group[];
  best_download: Row | null;
};

export type Work = { tmdb_id: number; kind: Kind; title: string; year: number | null };

export type WaitProposal =
  | { status: "confirm"; work: Work; season: number | null }
  | { status: "chosen"; work: Work; season: number | null }
  | { status: "choose"; options: Work[] }
  | { status: "unknown"; message: string }
  | { status: "catalog_down"; message: string };

export type WaitResult = { status: "added" | "already" | "catalog_down"; message: string | null };

export type RowResult = { status: "adding" } | { status: "already"; added: string };
