import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";

import { Button } from "../ui/Button";
import { EmptyState } from "../ui/EmptyState";
import { NoPoster } from "../ui/NoPoster";
import { Window } from "../ui/Window";
import { AddByName } from "./AddByName";
import { loadNextCheck, loadWaitPage } from "./api";
import { Builder } from "./Builder";
import { Countdown } from "./Countdown";
import { GROUPS, groupKey, groupName, inGroup, type GroupKey } from "./groups";
import type { WaitItem, WaitList } from "./types";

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
    <section aria-labelledby="section-title" className="page-top px-8 pb-8">
      <h1 id="section-title" className="font-heading text-3xl">Лист очікування</h1>
      <p className="mt-2 max-w-2xl text-muted">Шукаємо роздачі за твоїми умовами. Коли знайдемо кращу версію, перевіримо її та сповістимо про результат.</p>
      <div className="mt-4"><Countdown next={next} /></div>
      <div className="mt-6 grid gap-8">
        <AddByName onAdded={() => { setAttempt((n) => n + 1); }} />
        <Body state={state} group={group} onRetry={() => { setAttempt((n) => n + 1); }} />
      </div>
      {state.kind === "ready" && entryId !== null && <Open list={state.list} id={entryId} group={group} reload={reload} changed={patch} />}
    </section>
  );
}

function Body({ state, group, onRetry }: { state: State; group: GroupKey; onRetry: () => void }) {
  const navigate = useNavigate();
  const location = useLocation();
  if (state.kind === "loading") return <EmptyState>Завантаження…</EmptyState>;
  if (state.kind === "error") {
    return (
      <div role="alert" className="flex items-center gap-4 text-danger">
        <p>Не вдалося завантажити. Перевір, що slate працює, і спробуй ще раз.</p>
        <Button onClick={onRetry}>Повторити</Button>
      </div>
    );
  }
  const { items } = state.list;
  if (items.length === 0) return <EmptyState>Лист очікування порожній. Додай фільм чи серіал за назвою — slate стежитиме за роздачами.</EmptyState>;

  const shown = items.filter((item) => inGroup(item, group));
  const go = (search: string, replace = false) => { void navigate({ pathname: "/wait", search }, { replace, state: location.state as unknown }); };
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap gap-2" role="group" aria-label="Групи">
        {GROUPS.map(({ key, name }) => (
          <button key={key} type="button" aria-pressed={key === group} className="btn aria-pressed:border-accent-light aria-pressed:bg-secondary"
            onClick={() => { go(key === "all" ? "" : `?group=${key}`, true); }}>
            {name}{" "}
            <b className="figure">{String(items.filter((item) => inGroup(item, key)).length)}</b>
          </button>
        ))}
      </div>
      {shown.length === 0 ? (
        <EmptyState>{`У групі «${groupName(group)}» нічого немає`}</EmptyState>
      ) : (
        <ul aria-label="Постери" className="wait-grid">
          {shown.map((item) => (
            <li key={item.id}>
              <button type="button" aria-label={label(item)} className="wait-tile"
                onClick={() => { go(`?${group === "all" ? "" : `group=${group}&`}entry=${encodeURIComponent(item.id)}`); }}>
                {item.poster === null ? <NoPoster className="wall-poster" /> : <img src={item.poster} alt="" className="wall-poster" loading="lazy" />}
                <span className="wait-caption">{label(item)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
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
