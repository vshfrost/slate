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
  // Автододавання: `waiting` — ще нічого, `adding` — додається, `better` — додано, шукаємо краще, `error` — додати не вдалося.
  stage: WaitStage;
  auto: WaitAuto | null;
  // Версія для правки умов: чужа правка між читанням і збереженням — конфлікт 409.
  version: number;
  needs_language: boolean;
  conditions: WaitConditions;
  check: WaitCheck;
  // Знайдена роздача, яку людина ще не додала (`state: "found"`): найкраща за умовами запису. `null` — нема що додати.
  offer?: WaitOffer | null;
};

export type WaitStage = "waiting" | "adding" | "better" | "error";

export type WaitAuto = { method: "stream" | "download"; quality: string; others: number; error: string | null };

export type WaitConditions = { resolutions: string[]; ranges: string[]; sources: string[]; languages: string[]; auto_add: boolean };

export type WaitCheck = { state: "idle" | "checking"; checked: number; total: number; last_checked_at: string | null; error: string | null };

export type WaitOffer = { n: number; quality: string; method: "stream" | "download"; others: number };

// `GET /board/waitlist`: усі записи й мови налаштувань у їхньому порядку (з них вибирають мови умов).
export type WaitList = { items: WaitItem[]; languages: string[] };

export type WaitWork = { tmdb_id: number; kind: "movie" | "tv"; title: string; year: number | null; poster: string | null };

export type Proposal =
  | { status: "confirm"; work: WaitWork; season: number | null }
  | { status: "choose"; options: WaitWork[] }
  | { status: "unknown" | "catalog_down"; message: string };

export type AddResult = { status: "added" | "already" | "catalog_down"; message: string | null };
