import { useEffect, useLayoutEffect, useState } from "react";

import { Button } from "../ui/Button";
import { loadViewers, type Viewer } from "./viewers";

type State = { kind: "loading" } | { kind: "failed" } | { kind: "ready"; viewers: Viewer[] };

// «Акаунти»: лише перелік. Додавання, перемикання й входу нема, поки акаунт один.
export function Accounts({ onDrawn }: { onDrawn: () => void }) {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<State>({ kind: "loading" });
  useLayoutEffect(() => { onDrawn(); }, [onDrawn]);
  useEffect(() => {
    const controller = new AbortController();
    loadViewers(controller.signal).then(
      (viewers) => { setState({ kind: "ready", viewers }); },
      () => { if (!controller.signal.aborted) setState({ kind: "failed" }); },
    );
    return () => { controller.abort(); };
  }, [attempt]);

  if (state.kind === "loading") return <p role="status" className="text-muted">Завантаження…</p>;
  if (state.kind === "failed") {
    return (
      <div role="alert" className="flex items-center gap-4 text-danger">
        <p>Не вдалося завантажити акаунти</p>
        <Button onClick={() => { setState({ kind: "loading" }); setAttempt(attempt + 1); }}>Повторити</Button>
      </div>
    );
  }
  return (
    <ul aria-label="Акаунти">
      {state.viewers.map((viewer) => (
        <li key={viewer.id} className="st-line">
          <h3 className="st-title">{viewer.name}</h3>
        </li>
      ))}
    </ul>
  );
}
