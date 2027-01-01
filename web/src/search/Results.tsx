import { useRef, useState } from "react";

import { useKeepPlace, useSavedPlace } from "../place";
import { Button } from "../ui/Button";
import { Progress } from "../ui/Progress";
import { addRow, ApiError } from "./api";
import { Head } from "./Head";
import { RowItem, type Local } from "./RowItem";
import type { Row, SearchView } from "./types";
import { useRestart } from "./useRestart";
import { Wait } from "./Wait";

const REPLACE_TV = "Замінити поточну версію на телевізорі? Нова роздача стане активною.";
const BY_TEXT = "Пошук за текстом: перевір, що це потрібний твір";

// Що памʼятає видача, коли з неї йдуть: розгорнуті роздачі й прокрутку.
type Place = { open: number[]; scroll: number[] };

// Прокручується панель, а без постера — увесь екран.
const scrollable = (inside: Element | null): Element[] =>
  [inside?.closest(".sheet"), inside?.closest(".sheet-panel")].filter((part) => part != null);

// Вміст видачі: шапка, хід перевірки, групи за мовами, найкраще для скачування, лист очікування; збій, застарілий і порожній пошук — окремі стани.
export function Results({ view, labelId }: { view: SearchView; labelId: string }) {
  const [local, setLocal] = useState<Record<number, Local>>({});
  const [waiting, setWaiting] = useState(false);
  const again = useRestart(view);
  const saved = useSavedPlace("search") as Place | undefined;
  const [open, setOpen] = useState<ReadonlySet<number>>(() => new Set(saved?.open));
  const foot = useRef<HTMLDivElement>(null);
  useKeepPlace<Place>(
    "search",
    view.status === "checking" || view.status === "ready",
    () => ({ open: [...open], scroll: scrollable(foot.current).map((part) => part.scrollTop) }),
    (place) => { scrollable(foot.current).forEach((part, index) => { part.scrollTop = place.scroll[index] ?? 0; }); },
  );
  const toggle = (n: number) => {
    setOpen((all) => {
      const next = new Set(all);
      if (!next.delete(n)) next.add(n);
      return next;
    });
  };

  const put = (n: number, value: Local) => { setLocal((all) => ({ ...all, [n]: value })); };

  // `confirmed` — людина погодилась діяти проти поради; `replace` — що стрім видалить скачану версію.
  const send = (row: Row, confirmed = false, replace = false) => {
    put(row.n, { kind: "adding" });
    addRow(view.id, row.n, row.action, confirmed, replace).then(
      (result) => { put(row.n, result.status === "already" ? { kind: "already", text: result.added } : { kind: "adding" }); },
      (error: unknown) => {
        if (error instanceof ApiError && error.code === "needs_confirmation") put(row.n, { kind: "question", text: error.message });
        else if (error instanceof ApiError && error.code === "needs_replace_confirmation") put(row.n, { kind: "replace", text: error.message, confirmed });
        else put(row.n, { kind: "error", text: error instanceof Error ? error.message : "Не вдалося додати" });
      },
    );
  };
  // Є активна версія на телевізорі — спершу попереджаємо, що нова її замінить.
  const act = (row: Row) => {
    if (view.on_tv !== null) put(row.n, { kind: "tv", text: REPLACE_TV });
    else send(row);
  };
  const confirm = (row: Row, asked: Local) => {
    if (asked.kind === "question") send(row, true);
    else if (asked.kind === "replace") send(row, asked.confirmed, true);
    else send(row);
  };
  const cancel = (row: Row) => {
    setLocal((all) => Object.fromEntries(Object.entries(all).filter(([n]) => Number(n) !== row.n)));
  };

  const head = <Head view={view} labelId={labelId} busy={again.busy} onSeason={again.restart} />;
  const retry = (
    <div className="flex flex-wrap items-center gap-4">
      <Button variant="primary" disabled={again.busy} onClick={() => { again.restart(); }}>Повторити</Button>
      {again.error !== undefined && <p role="alert" className="text-danger">{again.error}</p>}
    </div>
  );

  if (view.status === "searching") return <>{head}<p role="status" className="text-muted">Шукаю в мережі…</p></>;
  if (view.status === "failed") return <>{head}<p role="alert" className="text-danger">{view.message}</p>{retry}</>;
  if (view.status === "expired") return <>{head}<p role="status">{view.message}</p>{retry}</>;

  const best = view.best_download;
  const bestInGroups = best !== null && view.groups.some((group) => group.rows.some((row) => row.n === best.n));
  const item = (row: Row) => (
    <RowItem key={row.n} row={row} local={local[row.n]} spaceLeft={view.space_left} open={open.has(row.n)} onToggle={toggle}
      onAct={act} onConfirm={confirm} onCancel={cancel} />
  );
  const empty = view.groups.length === 0 && best === null;

  return (
    <>
      {head}
      {view.status === "checking" && (
        <div className="grid gap-2">
          <p role="status">{`Перевірено ${String(view.checked)} зі ${String(view.total)}`}</p>
          <Progress label="Перевірено" value={view.total === 0 ? 0 : (view.checked / view.total) * 100} />
        </div>
      )}
      {!view.chosen && <p className="text-muted">{BY_TEXT}</p>}
      {view.message !== null && <p role="status" className="text-muted">{view.message}</p>}
      {view.notes.map((note) => <p key={note} className="text-muted">{note}</p>)}
      {view.groups.map((group) => (
        <section key={group.heading}>
          <h2 className="sheet-lang">{`${group.heading} · ${String(group.rows.length)}`}</h2>
          <ul className="rel-list">{group.rows.map(item)}</ul>
          {group.space_line != null && <p className="text-muted">{group.space_line}</p>}
        </section>
      ))}
      {best !== null && !bestInGroups && <ul className="rel-list">{item(best)}</ul>}
      {empty && view.status === "ready" && retry}
      <div ref={foot} className="rel-wait">
        <strong>Чекаєш на іншу версію?</strong>
        <Button onClick={() => { setWaiting(true); }}>Додати до листа очікування</Button>
      </div>
      {waiting && <Wait searchId={view.id} onClose={() => { setWaiting(false); }} />}
    </>
  );
}
