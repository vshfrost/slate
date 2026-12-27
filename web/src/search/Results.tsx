import { useState } from "react";

import { Button } from "../ui/Button";
import { Progress } from "../ui/Progress";
import { addRow, ApiError } from "./api";
import { RowItem, type Local } from "./RowItem";
import type { Row, SearchView } from "./types";
import { Wait } from "./Wait";

// Вміст вікна пошуку: прогрес, групи за мовами, найкраще для скачування, «Чекати».
export function Results({ view }: { view: SearchView }) {
  const [local, setLocal] = useState<Record<number, Local>>({});
  const [waiting, setWaiting] = useState(false);

  const put = (n: number, value: Local) => { setLocal((all) => ({ ...all, [n]: value })); };

  const press = (row: Row, replace = false) => {
    put(row.n, { kind: "adding" });
    addRow(view.id, row.n, row.action, false, replace).then(
      (result) => { put(row.n, result.status === "already" ? { kind: "already", text: result.added } : { kind: "adding" }); },
      (error: unknown) => {
        // Стрім видалить скачану версію: спершу питаємо, «Замінити» шле той самий запит із підтвердженням.
        if (error instanceof ApiError && error.code === "needs_replace_confirmation") put(row.n, { kind: "replace", text: error.message });
        else put(row.n, { kind: "error", text: error instanceof Error ? error.message : "Не вдалося додати" });
      },
    );
  };
  const cancel = (row: Row) => {
    setLocal((all) => Object.fromEntries(Object.entries(all).filter(([n]) => Number(n) !== row.n)));
  };

  if (view.status === "searching") return <p role="status" className="text-muted">Шукаю в мережі…</p>;
  if (view.status === "failed") return <p role="alert" className="text-danger">{view.message}</p>;
  if (view.status === "expired") return <p role="status">{view.message}</p>;

  const best = view.best_download;
  const bestInGroups = best !== null && view.groups.some((group) => group.rows.some((row) => row.n === best.n));
  const item = (row: Row) => <RowItem key={row.n} row={row} local={local[row.n]} onAct={press} onReplace={(r) => { press(r, true); }} onCancel={cancel} />;

  return (
    <div className="grid gap-6">
      {view.status === "checking" && (
        <div className="grid gap-2">
          <p role="status">{`Перевірено ${String(view.checked)} зі ${String(view.total)}`}</p>
          <Progress label="Перевірено" value={view.total === 0 ? 0 : (view.checked / view.total) * 100} />
        </div>
      )}
      {view.on_tv !== null && <p className="text-accent-light">{view.on_tv.hint}</p>}
      {view.message !== null && <p role="status" className="text-muted">{view.message}</p>}
      {view.notes.map((note) => <p key={note} className="text-muted">{note}</p>)}
      {view.groups.map((group) => (
        <section key={group.heading} className="grid gap-2">
          <h3 className="text-lg">{group.heading}</h3>
          <ul className="grid gap-2">{group.rows.map(item)}</ul>
          {group.space_line != null && <p className="text-muted">{group.space_line}</p>}
        </section>
      ))}
      {best !== null && !bestInGroups && <ul className="grid gap-2">{item(best)}</ul>}
      <div><Button onClick={() => { setWaiting(true); }}>Чекати</Button></div>
      {waiting && <Wait searchId={view.id} onClose={() => { setWaiting(false); }} />}
    </div>
  );
}
