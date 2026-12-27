import { Button } from "../ui/Button";
import { gigabytes, mbps } from "./format";
import type { Row } from "./types";

export type Local = { kind: "adding" } | { kind: "already"; text: string } | { kind: "error"; text: string } | { kind: "replace"; text: string };

const ACTION = { stream: "Стрімити", download: "Скачати" } as const;

// Один рядок роздачі: якість, відзнака, причина, «Є … · потрібно … · розмір» і одна дія.
type Props = { row: Row; local: Local | undefined; onAct: (row: Row) => void; onReplace: (row: Row) => void; onCancel: (row: Row) => void };

export function RowItem({ row, local, onAct, onReplace, onCancel }: Props) {
  const name = row.source === "" ? row.quality : `${row.quality} · ${row.source}`;
  const added = local?.kind === "already" ? local.text : row.added;
  return (
    <li aria-label={name} className="grid gap-1 rounded-card border border-line p-4">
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
      {added !== null ? (
        <p>{added}</p>
      ) : local?.kind === "adding" ? (
        <p>Додається…</p>
      ) : local?.kind === "replace" ? (
        <div className="grid gap-2">
          <p role="alert">{local.text}</p>
          <div className="flex items-center gap-4">
            <Button variant="primary" onClick={() => { onReplace(row); }}>Замінити</Button>
            <Button onClick={() => { onCancel(row); }}>Скасувати</Button>
          </div>
        </div>
      ) : (
        <div className="flex items-center gap-4">
          <Button variant="primary" onClick={() => { onAct(row); }}>{ACTION[row.action]}</Button>
          {local?.kind === "error" && <p role="alert" className="text-danger">{local.text}</p>}
        </div>
      )}
    </li>
  );
}
