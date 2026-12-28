import { useState } from "react";
import { Link, useLocation } from "react-router";

import { Button } from "../ui/Button";
import { gigabytes, mbps } from "../search/format";
import type { Row } from "../search/types";
import { keepWaiting, orderRow } from "../waitlist/api";
import type { Found } from "./types";

type Status = { kind: "idle" } | { kind: "adding" } | { kind: "kept" } | { kind: "error"; text: string };

// Знайдене з листа очікування: саме нічого не додається, людина вирішує — стрімити, скачати чи ще чекати.
// Видача — та сама, що дав би звичайний пошук: групи за мовами, поради, «найкраще для скачування».
export function FoundActions({ found }: { found: Found }) {
  const location = useLocation();
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const fail = (error: unknown) => { setStatus({ kind: "error", text: error instanceof Error ? error.message : "Не вдалося виконати. Спробуй ще раз." }); };

  const order = (number: number, action: "stream" | "download") => {
    orderRow(found.id, number, action).then(() => { setStatus({ kind: "adding" }); }, fail);
  };
  const keep = () => {
    keepWaiting(found.id).then(() => { setStatus({ kind: "kept" }); }, fail);
  };

  if (status.kind === "kept") return <p role="status" className="mt-6">Повернено в лист очікування</p>;
  const adding = status.kind === "adding";
  const search = found.search ?? null;
  const best = search?.best_download ?? null;
  const bestInGroups = best !== null && (search?.groups ?? []).some((group) => group.rows.some((row) => row.n === best.n));
  const pick = (row: Row) => (
    <li key={row.n} aria-label={row.source === "" ? row.quality : `${row.quality} · ${row.source}`} className="grid gap-1 rounded-card border border-line p-4">
      <div className="flex flex-wrap items-center gap-2">
        <strong className="font-medium">{row.quality}</strong>
        {row.source !== "" && <span className="text-muted">{row.source}</span>}
        {row.badge !== null && <span className="rounded-full bg-secondary px-2 text-xs text-text">{row.badge}</span>}
        {row.best_download && <span className="rounded-full bg-secondary px-2 text-xs text-text">Найкраще для скачування</span>}
      </div>
      <p>{row.reason}</p>
      {row.warning !== null && <p className="text-danger">{row.warning}</p>}
      <p className="text-muted">{`Є ${mbps(row.have_mbps)} · потрібно ${mbps(row.need_mbps)} · ${gigabytes(row.size)}`}</p>
      {row.title !== null && <p className="text-muted">{row.title}</p>}
      <div className="flex items-center gap-4">
        <Button variant="primary" disabled={adding} onClick={() => { order(row.n, "stream"); }}>Стрімити</Button>
        <Button disabled={adding} onClick={() => { order(row.n, "download"); }}>Скачати</Button>
      </div>
    </li>
  );
  return (
    <section aria-label="Знайдено" className="mt-6 grid gap-4">
      {search !== null ? (
        <>
          {search.notes.map((note) => <p key={note} className="text-muted">{note}</p>)}
          {search.groups.map((group) => (
            <section key={group.heading} className="grid gap-2">
              <h3 className="text-lg">{group.heading}</h3>
              <ul className="grid gap-2">{group.rows.map(pick)}</ul>
              {group.space_line != null && <p className="text-muted">{group.space_line}</p>}
            </section>
          ))}
          {best !== null && !bestInGroups && <ul className="grid gap-2">{pick(best)}</ul>}
        </>
      ) : (
        <ul className="grid gap-2">
          {found.rows.map((row) => (
            <li key={row.n} className="flex flex-wrap items-center gap-x-4 gap-y-2">
              <span>{row.quality}</span>
              <span className="text-muted">{row.ua ? "UA" : "без UA"}</span>
              <span className="text-muted">{gigabytes(row.size)}</span>
              {row.seeders !== null && <span className="text-muted">{`${String(row.seeders)} сидів`}</span>}
              <Button variant="primary" disabled={adding} onClick={() => { order(row.n, "stream"); }}>Стрімити</Button>
              <Button disabled={adding} onClick={() => { order(row.n, "download"); }}>Скачати</Button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="ghost" disabled={adding} onClick={keep}>Ще чекаємо</Button>
        {/* Умови запису відкриваються поверх листа; закриття вертає на цю картку. */}
        <Link to={{ pathname: "/wait", search: `?entry=${encodeURIComponent(found.id)}` }} state={{ from: location.pathname }} className="btn btn-ghost">Умови очікування</Link>
      </div>
      {adding && <p role="status">Додаємо. Хід видно на стіні.</p>}
      {status.kind === "error" && <p role="alert" className="text-danger">{status.text}</p>}
    </section>
  );
}
