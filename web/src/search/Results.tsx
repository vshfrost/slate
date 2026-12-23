import { useState } from "react";

import { Button } from "../ui/Button";
import { Progress } from "../ui/Progress";
import { Window } from "../ui/Window";
import { addRow, ApiError } from "./api";
import { RowItem, type Local } from "./RowItem";
import type { Action, Row, SearchView } from "./types";
import { Wait } from "./Wait";

const NEEDS_CONFIRMATION = "needs_confirmation";

// Вміст вікна пошуку: прогрес, групи за мовами, найкраще для скачування, «Інші варіанти», «Чекати».
export function Results({ view }: { view: SearchView }) {
  const [local, setLocal] = useState<Record<number, Local>>({});
  const [more, setMore] = useState(false);
  const [asking, setAsking] = useState<Row | null>(null);
  const [waiting, setWaiting] = useState(false);

  const put = (n: number, value: Local) => { setLocal((all) => ({ ...all, [n]: value })); };

  const act = (row: Row, action: Action, confirmed: boolean) => {
    setAsking(null);
    put(row.n, { kind: "adding" });
    addRow(view.id, row.n, action, confirmed).then(
      (result) => { put(row.n, result.status === "already" ? { kind: "already", text: result.added } : { kind: "adding" }); },
      (error: unknown) => {
        if (error instanceof ApiError && error.code === NEEDS_CONFIRMATION) {
          setLocal((all) => Object.fromEntries(Object.entries(all).filter(([key]) => key !== String(row.n))));
          setAsking(row);
        } else {
          put(row.n, { kind: "error", text: error instanceof Error ? error.message : "Не вдалося додати" });
        }
      },
    );
  };
  // Рядок без поради: спершу питаємо, що з ним робити.
  const press = (row: Row) => {
    if (row.action === "ask") setAsking(row);
    else act(row, row.action, false);
  };

  if (view.status === "searching") return <p role="status" className="text-muted">Шукаю в мережі…</p>;
  if (view.status === "failed") return <p role="alert" className="text-danger">{view.message}</p>;
  if (view.status === "expired") return <p role="status">{view.message}</p>;

  const best = view.best_download;
  const bestInGroups = best !== null && view.groups.some((group) => group.rows.some((row) => row.n === best.n));
  const others = view.others.filter((row) => row.n !== best?.n);
  const item = (row: Row) => <RowItem key={row.n} row={row} local={local[row.n]} onAct={press} />;

  return (
    <div className="grid gap-6">
      {view.status === "checking" && (
        <div className="grid gap-2">
          <p role="status">{`Перевірено ${String(view.checked)} зі ${String(view.total)}`}</p>
          <Progress label="Перевірено" value={view.total === 0 ? 0 : (view.checked / view.total) * 100} />
        </div>
      )}
      {view.on_tv !== null && <p className="text-accent">{view.on_tv.hint}</p>}
      {view.message !== null && <p role="status" className="text-muted">{view.message}</p>}
      {view.notes.map((note) => <p key={note} className="text-muted">{note}</p>)}
      {view.groups.map((group) => (
        <section key={group.heading} className="grid gap-2">
          <h3 className="text-lg">{group.heading}</h3>
          <ul className="grid gap-2">{group.rows.map(item)}</ul>
        </section>
      ))}
      {best !== null && !bestInGroups && <ul className="grid gap-2">{item(best)}</ul>}
      {others.length > 0 && (
        <section className="grid gap-2">
          <Button aria-expanded={more} onClick={() => { setMore(!more); }}>Інші варіанти</Button>
          {more && <ul className="grid gap-2">{others.map(item)}</ul>}
        </section>
      )}
      <div><Button onClick={() => { setWaiting(true); }}>Чекати</Button></div>
      {waiting && <Wait searchId={view.id} onClose={() => { setWaiting(false); }} />}
      {asking !== null && (
        <Window title="Роздача" onClose={() => { setAsking(null); }}>
          <div className="grid gap-4">
            <p>{asking.source === "" ? asking.quality : `${asking.quality} · ${asking.source}`}</p>
            <p>{asking.reason}</p>
            <p>Стрімити, скачати чи ні?</p>
            <div className="flex gap-2">
              <Button variant="primary" onClick={() => { act(asking, "stream", true); }}>Стрімити</Button>
              <Button variant="primary" onClick={() => { act(asking, "download", true); }}>Скачати</Button>
              <Button variant="ghost" onClick={() => { setAsking(null); }}>Ні</Button>
            </div>
          </div>
        </Window>
      )}
    </div>
  );
}
