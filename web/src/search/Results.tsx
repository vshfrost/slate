import { useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router";

import { Icon } from "../icons/Icon";
import { useKeepPlace, useSavedPlace } from "../place";
import { Button } from "../ui/Button";
import { Progress } from "../ui/Progress";
import { addRow, ApiError } from "./api";
import { amount } from "./format";
import { Head } from "./Head";
import type { Action, Row, SearchView } from "./types";
import { rememberReady, useRestart } from "./useRestart";
import { useStartSearch } from "./useStartSearch";
import { DOWNLOADS_DOWN, PAUSES_ASK, Version, type Local } from "./Version";
import { Wait } from "./Wait";
import { betterText, howOf } from "./words";

const REPLACE_TV = "Замінити поточну версію на телевізорі? Нова роздача стане активною.";
const BY_TEXT = "Пошук за текстом: перевір, що це потрібний твір";

// Що памʼятає видача, коли з неї йдуть: версії з розгорнутими характеристиками, «Інші версії» й прокрутку.
type Place = { open: number[]; others: boolean | undefined; scroll: number[] };

// Прокручується панель, а без постера — увесь екран.
const scrollable = (inside: Element | null): Element[] =>
  [inside?.closest(".sheet"), inside?.closest(".sheet-panel")].filter((part) => part != null);

const Setting = ({ to, children }: { to: string; children: string }) => (
  <Link to={to} className="rel-link">{children}<Icon name="arrow-up-right" size={16} /></Link>
);

// Екран версій: шапка, хід перевірки, одна картка «Рекомендуємо», «Інші версії» і підвал; збій, застарілий і порожній пошук — окремі стани.
export function Results({ view, labelId }: { view: SearchView; labelId: string }) {
  const [local, setLocal] = useState<Record<number, Local>>({});
  const [waiting, setWaiting] = useState(false);
  const again = useRestart(view);
  const text = useStartSearch(() => undefined);
  const saved = useSavedPlace("search") as Place | undefined;
  const [open, setOpen] = useState<ReadonlySet<number>>(() => new Set(saved?.open));
  const [folded, setFolded] = useState<boolean | undefined>(saved?.others);
  const sending = useRef(new Set<number>()); // версії, які додаються просто зараз: повтору нема
  const foldId = useId();
  const foot = useRef<HTMLDivElement>(null);
  useKeepPlace<Place>(
    "search",
    view.status === "checking" || view.status === "ready",
    () => ({ open: [...open], others: folded, scroll: scrollable(foot.current).map((part) => part.scrollTop) }),
    (place) => { scrollable(foot.current).forEach((part, index) => { part.scrollTop = place.scroll[index] ?? 0; }); },
  );
  useEffect(() => {
    if (view.status === "ready") rememberReady(view);
  }, [view]);

  const toggle = (n: number) => {
    setOpen((all) => {
      const next = new Set(all);
      if (!next.delete(n)) next.add(n);
      return next;
    });
  };
  const put = (n: number, value: Local) => { setLocal((all) => ({ ...all, [n]: value })); };

  // `confirmed` — людина погодилась діяти проти поради; `replace` — що стрім видалить скачану версію.
  const send = (row: Row, action: Action, confirmed = false, replace = false) => {
    if (sending.current.has(row.n)) return;
    sending.current.add(row.n);
    put(row.n, { kind: "sending" });
    const done = (value: Local) => { sending.current.delete(row.n); put(row.n, value); };
    addRow(view.id, row.n, action, confirmed, replace).then(
      (result) => { done(result.status === "already" ? { kind: "already", text: result.added } : { kind: "adding" }); },
      (error: unknown) => {
        if (error instanceof ApiError && error.code === "needs_confirmation") done({ kind: "question", text: row.warning === null ? error.message : PAUSES_ASK });
        else if (error instanceof ApiError && error.code === "needs_replace_confirmation") done({ kind: "replace", text: error.message, confirmed });
        else if (error instanceof ApiError && error.code === "speed_dropped") done({ kind: "dropped", text: error.message });
        else done({ kind: "error", text: error instanceof Error ? error.message : "Не вдалося додати" });
      },
    );
  };
  // Є активна версія на телевізорі — спершу попереджаємо, що нова її замінить.
  const act = (row: Row, action: Action) => {
    if (view.on_tv !== null) put(row.n, { kind: "tv", text: REPLACE_TV });
    else send(row, action);
  };
  const confirm = (row: Row, action: Action, asked: Local) => {
    if (asked.kind === "question") send(row, action, true);
    else if (asked.kind === "replace") send(row, action, asked.confirmed, true);
    else send(row, action);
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

  if (view.status === "searching") return <>{head}<p role="status" className="text-muted">Шукаю</p></>;
  if (view.status === "failed") return <>{head}<p role="alert" className="text-danger">{view.message}</p>{retry}</>;
  if (view.status === "expired") return <>{head}<p role="status">{view.message}</p>{retry}</>;

  const advice = view.recommendation;
  const main = advice === null ? undefined : view.versions.find((row) => row.n === advice.n);
  const recommended = advice !== null && main !== undefined ? advice : null;
  const rest = view.versions.filter((row) => row.n !== main?.n);
  const empty = view.versions.length === 0 && advice === null;
  const actionOf = (row: Row): Action => (recommended !== null && row.n === recommended.n ? recommended.action : row.action);
  const downDown = advice?.better?.reason_code === "downloads_down";
  // Скачування неможливе: qBittorrent мовчить чи файл не влазить у залишок місця. Стрім місця не потребує.
  const blockOf = (row: Row): string | null => {
    if (downDown) return DOWNLOADS_DOWN;
    const left = view.space_left;
    return left !== null && row.size > 0 && row.size > left ? `Бракує ${amount(row.size - left)}. Потрібно ${amount(row.size)}, доступно ${amount(left)}` : null;
  };
  const item = (row: Row, isMain: boolean) => {
    const action = actionOf(row);
    const better = isMain && advice?.better != null ? betterText(advice.better, view.versions.find((one) => one.n === advice.better?.n)?.quality ?? null) : null;
    return (
      <Version key={row.n} row={row} main={isMain} season={view.kind === "tv" ? view.season : null} action={action} tv={view.on_tv !== null}
        note={isMain && recommended !== null ? recommended.reason : howOf(action, row)} better={better} block={blockOf(row)}
        local={local[row.n]} specs={open.has(row.n)} onSpecs={toggle} onAct={act} onConfirm={confirm} onCancel={cancel} />
    );
  };
  const listTitle = recommended === null ? "Усі версії" : "Інші версії";
  const listOpen = folded ?? recommended === null;

  return (
    <>
      {head}
      {view.status === "checking" && (
        <div className="grid gap-2">
          <p role="status">{`Перевірено ${String(view.checked)} з ${String(view.total)}`}</p>
          <Progress label="Перевірено" value={view.total === 0 ? 0 : (view.checked / view.total) * 100} />
        </div>
      )}
      {!view.chosen && <p className="text-muted">{BY_TEXT}</p>}
      {view.message !== null && <p role="status" className="text-muted">{view.message}</p>}
      {view.notes.map((note) => <p key={note} className="text-muted">{note}</p>)}
      {main !== undefined && recommended !== null && item(main, true)}
      {rest.length > 0 && (
        <div className="rel-others">
          <button type="button" className="rel-fold" aria-expanded={listOpen} aria-controls={foldId} onClick={() => { setFolded(!listOpen); }}>
            <Icon name="caret-right" size={16} className="rel-caret" />{`${listTitle} · ${String(rest.length)}`}
          </button>
          <div id={foldId} role="group" aria-label={listTitle} hidden={!listOpen}>
            <ul className="rel-list">{rest.map((row) => item(row, false))}</ul>
          </div>
        </div>
      )}
      {empty && retry}
      <div ref={foot} className="rel-wait">
        <strong>Чекаєш на іншу версію?</strong>
        <div className="flex flex-wrap items-center gap-4">
          {empty && view.chosen && <Button disabled={text.busy} onClick={() => { text.start(view.query); }}>Шукати за текстом</Button>}
          <Button onClick={() => { setWaiting(true); }}>{empty ? "Увімкнути автопошук" : "Додати до автопошуку"}</Button>
        </div>
        <div className="rel-links">
          <Setting to="/settings/quality">Якість відтворення</Setting>
          <Setting to="/settings/languages">Мови пошуку</Setting>
        </div>
        {text.error !== undefined && <p role="alert" className="text-danger">{text.error}</p>}
      </div>
      {waiting && <Wait searchId={view.id} onClose={() => { setWaiting(false); }} />}
    </>
  );
}
