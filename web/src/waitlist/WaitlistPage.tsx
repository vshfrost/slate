import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";

import { Icon } from "../icons/Icon";
import { Button } from "../ui/Button";
import { EmptyState } from "../ui/EmptyState";
import { NoPoster } from "../ui/NoPoster";
import { Window } from "../ui/Window";
import { loadNextCheck, loadWaitPage } from "./api";
import { Builder } from "./Builder";
import { Countdown } from "./Countdown";
import { GROUPS, groupKey, groupName, groupOf, inGroup, type GroupKey } from "./groups";
import type { WaitItem, WaitList } from "./types";
import { Waves } from "./Waves";
import "./waitlist.css";
import "../wall.css";

type State = { kind: "loading" } | { kind: "error" } | { kind: "ready"; list: WaitList };

const POLL = 2000;
const label = (item: WaitItem) => (item.season === null ? item.title : `${item.title} · сезон ${String(item.season)}`);

// Розділ «Лист очікування»: відлік до перевірки, групи й постери; клік по постеру відкриває умови тайтла.
// Адреса тримає групу (`?group=`) і відкритий запис (`?entry=`): «Назад» і оновлення сторінки працюють.
export function WaitlistPage() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [next, setNext] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [params] = useSearchParams();
  const group = groupKey(params.get("group"));
  const entryId = params.get("entry");
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  // Тиха перезавантага: список не блимає «Завантаження…».
  const reload = useCallback(async () => {
    const list = await loadWaitPage(new AbortController().signal);
    if (alive.current) setState({ kind: "ready", list });
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadWaitPage(controller.signal).then(
      (list) => { setState({ kind: "ready", list }); },
      () => { if (!controller.signal.aborted) setState({ kind: "error" }); },
    );
    loadNextCheck(controller.signal).then(setNext, () => { setNext(null); });
    return () => { controller.abort(); };
  }, [attempt]);

  // Поки йде перевірка, хід оновлюється з сервера.
  const running = state.kind === "ready" && state.list.items.some((item) => item.check.state === "checking");
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => { void reload().catch(() => undefined); }, POLL);
    return () => { clearInterval(timer); };
  }, [running, reload]);

  const patch = (saved: WaitItem) => {
    setState((now) => (now.kind === "ready" ? { kind: "ready", list: { ...now.list, items: now.list.items.map((item) => (item.id === saved.id ? saved : item)) } } : now));
  };

  return (
    <section aria-labelledby="section-title" className="wait-page page-top">
      <div className="wait-stage">
        <div className="wait-intro">
          <h1 id="section-title">Лист очікування</h1>
          <p>Шукаємо роздачі за твоїми умовами. Коли знайдемо кращу версію, перевіримо її та сповістимо про результат.</p>
        </div>
        <Countdown next={next} />
      </div>
      <Waves next={next} />
      <Body state={state} group={group} onRetry={() => { setAttempt((n) => n + 1); }} />
      {state.kind === "ready" && entryId !== null && <Open list={state.list} id={entryId} group={group} reload={reload} changed={patch} />}
    </section>
  );
}

const flag = (item: WaitItem) => (item.check.state === "checking" ? "Перевіряємо…" : groupName(groupOf(item)));

function Body({ state, group, onRetry }: { state: State; group: GroupKey; onRetry: () => void }) {
  const navigate = useNavigate();
  const location = useLocation();
  if (state.kind === "loading") return <div className="wait-note"><EmptyState>Завантаження…</EmptyState></div>;
  if (state.kind === "error") {
    return (
      <div role="alert" className="wait-note flex items-center gap-4 text-danger">
        <p>Не вдалося завантажити. Перевір, що slate працює, і спробуй ще раз.</p>
        <Button onClick={onRetry}>Повторити</Button>
      </div>
    );
  }
  const { items } = state.list;
  if (items.length === 0) {
    return (
      <div className="wait-note">
        <EmptyState>Лист очікування порожній. Знайди фільм чи серіал у пошуку й натисни «Додати до листа очікування» — slate стежитиме за роздачами.</EmptyState>
      </div>
    );
  }

  const shown = items.filter((item) => inGroup(item, group));
  const go = (search: string, replace = false) => { void navigate({ pathname: "/wait", search }, { replace, state: location.state as unknown }); };
  return (
    <Row
      groups={
        <div className="wait-groups" role="group" aria-label="Групи">
          {GROUPS.map(({ key, name }) => (
            <button key={key} type="button" aria-pressed={key === group} className="btn"
              onClick={() => { go(key === "all" ? "" : `?group=${key}`, true); }}>
              {name}{" "}
              <b className="wait-count">{String(items.filter((item) => inGroup(item, key)).length)}</b>
            </button>
          ))}
        </div>
      }
      rows={shown}
      empty={`У групі «${groupName(group)}» нічого немає`}
      open={(item) => { go(`?${group === "all" ? "" : `group=${group}&`}entry=${encodeURIComponent(item.id)}`); }}
    />
  );
}

// Групи й клавіші гортання в одному рядку, під ним один ряд постерів, що гортається. Гортати нема куди — клавіша вимкнена.
function Row({ groups, rows, empty, open }: { groups: ReactNode; rows: WaitItem[]; empty: string; open: (item: WaitItem) => void }) {
  const list = useRef<HTMLUListElement>(null);
  const [reach, setReach] = useState({ back: false, forth: false });

  const measure = useCallback(() => {
    const node = list.current;
    if (node === null) { setReach({ back: false, forth: false }); return; }
    setReach({ back: node.scrollLeft > 1, forth: node.scrollLeft + node.clientWidth < node.scrollWidth - 1 });
  }, []);

  useEffect(() => {
    measure();
    const node = list.current;
    if (node === null) return;
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    return () => { observer.disconnect(); };
  }, [measure, rows]);

  const slide = (way: 1 | -1) => {
    const node = list.current;
    const first = node?.firstElementChild;
    if (node === null || !first) return;
    const behavior = matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth";
    node.scrollBy({ left: way * (first.getBoundingClientRect().width + 5), behavior });
  };

  return (
    <>
      <div className="wait-bar">
        {groups}
        <div className="wait-arrows">
          <button type="button" className="btn wait-arrow" aria-label="Попередні постери" disabled={!reach.back} onClick={() => { slide(-1); }}><Icon name="arrow-left" size={18} /></button>
          <button type="button" className="btn wait-arrow" aria-label="Наступні постери" disabled={!reach.forth} onClick={() => { slide(1); }}><Icon name="arrow-right" size={18} /></button>
        </div>
      </div>
      {rows.length === 0 ? (
        <div className="wait-note"><EmptyState>{empty}</EmptyState></div>
      ) : (
        <ul ref={list} aria-label="Постери" className="wait-row" onScroll={measure}>
          {rows.map((item) => (
            <li key={item.id}>
              <button type="button" aria-label={label(item)} className="wait-tile" onClick={() => { open(item); }}>
                {item.poster === null ? <NoPoster className="wall-poster" /> : <img src={item.poster} alt="" className="wall-poster" loading="lazy" />}
                <b data-flag="" className={item.stage === "error" ? "wait-flag wait-flag-problem" : "wait-flag"}>{flag(item)}</b>
                <span className="wait-caption">{label(item)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

// Відкритий запис: умови тайтла. Закриття повертає туди, звідки відкрито (картка, пошук), а з листа — до тієї самої групи.
function Open({ list, id, group, reload, changed }: { list: WaitList; id: string; group: GroupKey; reload: () => Promise<void>; changed: (item: WaitItem) => void }) {
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from;
  const close = () => {
    // Відкрито з іншої сторінки в цій вкладці: крок назад вертає туди ж із усім, що там було.
    if (from !== undefined && location.key !== "default") void navigate(-1);
    else void navigate(from ?? { pathname: "/wait", search: group === "all" ? "" : `?group=${group}` }, { replace: true });
  };
  const item = list.items.find((one) => one.id === id);
  if (item === undefined) {
    return (
      <Window title="Запису нема в листі" onClose={close}>
        <p>Цей запис уже прибрано з листа очікування.</p>
      </Window>
    );
  }
  return <Builder key={item.id} item={item} languages={list.languages} onClose={close} onRemoved={close} reload={reload} changed={changed} />;
}
