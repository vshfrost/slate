import { useState } from "react";

import { Button } from "../ui/Button";
import { gigabytes } from "../search/format";
import { keepWaiting, orderRow } from "../waitlist/api";
import type { Found } from "./types";

type Status = { kind: "idle" } | { kind: "adding" } | { kind: "kept" } | { kind: "error"; text: string };

// Знайдене з листа очікування: саме нічого не додається, людина вирішує — стрімити, скачати чи ще чекати.
export function FoundActions({ found }: { found: Found }) {
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const fail = (error: unknown) => { setStatus({ kind: "error", text: error instanceof Error ? error.message : "Не вдалося виконати. Спробуй ще раз." }); };

  const order = (number: number, action: "stream" | "download") => {
    orderRow(found.id, number, action).then(() => { setStatus({ kind: "adding" }); }, fail);
  };
  const keep = () => {
    keepWaiting(found.id).then(() => { setStatus({ kind: "kept" }); }, fail);
  };

  if (status.kind === "kept") return <p role="status" className="mt-6">Повернено в лист очікування</p>;
  return (
    <section aria-label="Знайдено" className="mt-6 grid gap-4">
      <ul className="grid gap-2">
        {found.rows.map((row) => (
          <li key={row.n} className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <span>{row.quality}</span>
            <span className="text-muted">{row.ua ? "UA" : "без UA"}</span>
            <span className="text-muted">{gigabytes(row.size)}</span>
            {row.seeders !== null && <span className="text-muted">{`${String(row.seeders)} сидів`}</span>}
            <Button variant="primary" disabled={status.kind === "adding"} onClick={() => { order(row.n, "stream"); }}>Стрімити</Button>
            <Button disabled={status.kind === "adding"} onClick={() => { order(row.n, "download"); }}>Скачати</Button>
          </li>
        ))}
      </ul>
      <div>
        <Button variant="ghost" disabled={status.kind === "adding"} onClick={keep}>Ще чекаємо</Button>
      </div>
      {status.kind === "adding" && <p role="status">Додаємо. Хід видно на стіні.</p>}
      {status.kind === "error" && <p role="alert" className="text-danger">{status.text}</p>}
    </section>
  );
}
