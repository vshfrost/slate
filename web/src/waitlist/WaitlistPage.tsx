import { useCallback, useEffect, useState } from "react";

import { Button } from "../ui/Button";
import { EmptyState } from "../ui/EmptyState";
import { NoPoster } from "../ui/NoPoster";
import { Window } from "../ui/Window";
import { AddByName } from "./AddByName";
import { loadWaitlist, removeEntry } from "./api";
import type { WaitItem } from "./types";

type State = { kind: "loading" } | { kind: "error" } | { kind: "ready"; items: WaitItem[] };

const added = (iso: string) => new Date(iso).toLocaleDateString("uk-UA", { day: "numeric", month: "long", year: "numeric" });

// Розділ «Лист очікування»: лише те, чого ще чекаємо. Знайдене лежить на стіні.
export function WaitlistPage() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const reload = useCallback(() => { setAttempt((n) => n + 1); }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadWaitlist(controller.signal).then(
      (items) => { setState({ kind: "ready", items }); },
      () => { if (!controller.signal.aborted) setState({ kind: "error" }); },
    );
    return () => { controller.abort(); };
  }, [attempt]);

  return (
    <section aria-labelledby="section-title" className="px-8 py-8">
      <h1 id="section-title" className="font-heading text-3xl font-light">Лист очікування</h1>
      <div className="mt-6 grid gap-8">
        <AddByName onAdded={reload} />
        <List state={state} onChanged={reload} />
      </div>
    </section>
  );
}

function List({ state, onChanged }: { state: State; onChanged: () => void }) {
  const [asking, setAsking] = useState<WaitItem | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  if (state.kind === "loading") return <EmptyState>Завантаження…</EmptyState>;
  if (state.kind === "error") {
    return (
      <div role="alert" className="flex items-center gap-4 text-danger">
        <p>Не вдалося завантажити. Перевір, що slate працює, і спробуй ще раз.</p>
        <Button onClick={onChanged}>Повторити</Button>
      </div>
    );
  }
  if (state.items.length === 0) return <EmptyState>Лист очікування порожній</EmptyState>;

  const remove = (item: WaitItem) => {
    setAsking(null);
    removeEntry(item.id).then(
      () => { setFailed(null); onChanged(); },
      (error: unknown) => { setFailed(error instanceof Error ? error.message : "Не вдалося прибрати"); onChanged(); },
    );
  };

  return (
    <>
      {failed !== null && <p role="alert" className="text-danger">{failed}</p>}
      <ul className="grid gap-4">
        {state.items.map((item) => (
          <li key={item.id} className="flex items-center gap-4">
            {item.poster === null ? <NoPoster className="w-16 shrink-0" /> : <img src={item.poster} alt={item.title} className="aspect-[2/3] w-16 shrink-0 object-cover" />}
            <div className="grow">
              <p className="text-lg">{item.title}</p>
              <p className="flex flex-wrap gap-x-4 text-muted">
                {item.year !== null && <span>{item.year}</span>}
                {item.season !== null && <span>{`Сезон ${String(item.season)}`}</span>}
                <span>{`Додано ${added(item.added_at)}`}</span>
              </p>
            </div>
            <Button variant="danger" aria-label={`Прибрати «${item.title}»`} onClick={() => { setAsking(item); }}>Прибрати</Button>
          </li>
        ))}
      </ul>
      {asking !== null && (
        <Window title="Прибрати з листа" onClose={() => { setAsking(null); }}>
          <p>{`Прибрати «${asking.title}» з листа очікування?`}</p>
          <div className="mt-4 flex gap-2">
            <Button variant="danger" onClick={() => { remove(asking); }}>Прибрати</Button>
            <Button variant="ghost" onClick={() => { setAsking(null); }}>Скасувати</Button>
          </div>
        </Window>
      )}
    </>
  );
}
