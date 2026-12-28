import { Icon } from "../icons/Icon";
import { Button } from "../ui/Button";
import { amount, gigabytes, mbps } from "./format";
import type { Row } from "./types";

// `tv` — на телевізорі вже є активна версія, нова її замінить; `question` — дія проти поради рядка;
// `replace` — стрім видалить скачану версію (питає сервер). Усі три чекають «Замінити» чи «Додати все одно».
export type Local =
  | { kind: "adding" }
  | { kind: "already"; text: string }
  | { kind: "error"; text: string }
  | { kind: "tv"; text: string }
  | { kind: "question"; text: string }
  | { kind: "replace"; text: string; confirmed: boolean };

const ACTION = { stream: "Стрімити", download: "Скачати" } as const;

// Мітка сервера починається з емодзі («✅ вже на стрімі»): на екрані лишається лише текст, а позначку дає значок.
const plain = (label: string) => label.replace(/^[^\p{L}\p{N}]+/u, "");

// Один рядок роздачі: якість, відзнака, порада, «Є … · потрібно … · розмір» і одна дія.
type Props = {
  row: Row;
  local: Local | undefined;
  spaceLeft: number | null;
  onAct: (row: Row) => void;
  onConfirm: (row: Row, local: Local) => void;
  onCancel: (row: Row) => void;
};

export function RowItem({ row, local, spaceLeft, onAct, onConfirm, onCancel }: Props) {
  const name = row.source === "" ? row.quality : `${row.quality} · ${row.source}`;
  const added = local?.kind === "already" ? local.text : row.added;
  // Скачування не вміщається в залишок: кнопку вимкнено, видно, скільки бракує.
  const short = row.action === "download" && spaceLeft !== null && row.size > 0 && row.size > spaceLeft ? row.size - spaceLeft : null;
  const asking = local?.kind === "tv" || local?.kind === "question" || local?.kind === "replace";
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
      {row.title !== null && <p className="text-danger">{`Сумнівний збіг: ${row.title}`}</p>}
      {added !== null ? (
        <div className="flex flex-wrap items-center gap-2">
          <Icon name="check" size={18} />
          <span>Вже додано</span>
          {plain(added) !== "" && <span className="text-muted">{plain(added)}</span>}
        </div>
      ) : local?.kind === "adding" ? (
        <p>Додається…</p>
      ) : asking ? (
        <div className="grid gap-2">
          <p role="alert">{local.text}</p>
          <div className="flex items-center gap-4">
            <Button variant="primary" onClick={() => { onConfirm(row, local); }}>{local.kind === "question" ? "Додати все одно" : "Замінити"}</Button>
            <Button onClick={() => { onCancel(row); }}>Скасувати</Button>
          </div>
        </div>
      ) : (
        <div className="grid gap-2">
          <div className="flex items-center gap-4">
            <Button variant="primary" disabled={short !== null} onClick={() => { onAct(row); }}>{ACTION[row.action]}</Button>
            {local?.kind === "error" && <p role="alert" className="text-danger">{local.text}</p>}
          </div>
          {short !== null && spaceLeft !== null && <p className="text-danger">{`Бракує ${amount(short)}. Потрібно ${amount(row.size)}, доступно ${amount(spaceLeft)}`}</p>}
        </div>
      )}
    </li>
  );
}
