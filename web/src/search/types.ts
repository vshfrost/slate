// Відповіді API пошуку з борди (app/infrastructure/http/board_searches.py). Лінків роздач у них нема.
export type Action = "stream" | "download";

// Що прочитано з файлу роздачі (`docs/new-ui/api.md`, «Видача версій»); `null` у рядку — файл не читали.
export type Facts = {
  video: { codec: string | null; width: number | null; height: number | null; hdr: string | null } | null;
  audio: { language: string | null; title: string | null; channels: number | null; state: LanguageState }[];
  subtitles: { language: string | null; format: string | null }[];
};

export type LanguageState = "confirmed" | "likely" | "unknown";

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
  facts: Facts | null;
  episodes: { have: number; total: number | null; source: "files" | "name" } | null;
  languages: string[]; // короткі коди мов, які вдалося встановити
  language_state: LanguageState | null; // null — файл ще не перевіряли
  tracker: string;
  page_url: string | null; // сторінка роздачі на трекері; null — адреси нема
  speed_source: "measured" | "estimated" | null; // звідки have_mbps; null — швидкість невідома
  measured_at: string | null;
  long_check: "idle" | "running" | "done" | "failed";
};

// Краща версія, яку зараз додати не можна.
export type Better = { n: number; reason_code: "no_space" | "downloads_down" | "unread"; reason: string; missing_bytes: number | null };

// Одна версія й спосіб: `n` — номер рядка в `versions`.
export type Recommendation = {
  n: number;
  action: Action;
  reason_code: "speed_ok" | "download_better";
  reason: string;
  better: Better | null;
};

export type Group = { heading: string; rows: Row[]; space_line?: string | null };

export type Status = "searching" | "checking" | "ready" | "failed" | "expired";

export type Kind = "movie" | "tv";

// Тайтл каталогу: `GET /board/catalog?query=&group=series` (app/application/board/catalog_search.py).
// Серіал іде один раз; `seasons` — кількість сезонів (null — фільм чи невідомо).
export type CatalogTitle = {
  tmdb_id: number;
  kind: Kind;
  title: string;
  year: number | null;
  poster: string | null;
  in_collection: boolean;
  in_waitlist: boolean;
  seasons: number | null;
};

// `title` — запит без номера сезону, `season` — розпізнаний номер у його кінці (null — нема).
export type CatalogAnswer = { title: string; season: number | null; items: CatalogTitle[] };

// Сезон серіалу в сітці: `GET /board/catalog/seasons?tmdb_id=&group=series`.
export type SeasonRow = { season: number; episodes: number | null; upcoming: boolean; in_collection: boolean; in_waitlist: boolean };

// `none` — каталог відповів, але сезонів нема; `catalog_down` — не відповів.
export type SeasonGrid = { status: "ok" | "none" | "catalog_down"; items: SeasonRow[] };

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
  hidden: { no_language: number; few_seeders: number };
  versions: Row[]; // усі придатні версії, найкращі першими
  recommendation: Recommendation | null; // null — `message` каже чому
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
