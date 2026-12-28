import { useEffect, useState } from "react";

import { Button } from "../ui/Button";
import { Window } from "../ui/Window";
import { confirmWork, loadProposal } from "./api";
import type { WaitProposal, Work } from "./types";

const named = (work: Work) => (work.year === null ? work.title : `${work.title} (${String(work.year)})`);

// Кладе твір у лист очікування й показує, що вийшло.
function add(searchId: string, work: Work, setState: (state: State) => void): void {
  confirmWork(searchId, work).then(
    (result) => {
      if (result.status === "added") setState({ kind: "done", text: "Додано в лист очікування" });
      else if (result.status === "already") setState({ kind: "done", text: "Цей твір уже в листі очікування" });
      else setState({ kind: "error", text: result.message ?? "Каталог не відповідає — у лист не додано." });
    },
    (error: unknown) => { setState({ kind: "error", text: error instanceof Error ? error.message : "Не вдалося додати" }); },
  );
}

type State = { kind: "loading" } | { kind: "proposal"; proposal: WaitProposal } | { kind: "done"; text: string } | { kind: "error"; text: string };

// «Додати до листа очікування»: пошук за текстом спершу питає, чи це той твір; вибраний тайтл лягає в лист одразу.
export function Wait({ searchId, onClose }: { searchId: string; onClose: () => void }) {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    loadProposal(searchId).then(
      (proposal) => {
        // Тайтл уже вибрано в пошуку (з сезоном): питати нічого, він одразу лягає в лист.
        if (proposal.status === "chosen") add(searchId, proposal.work, setState);
        else setState({ kind: "proposal", proposal });
      },
      (error: unknown) => { setState({ kind: "error", text: error instanceof Error ? error.message : "Не вдалося запитати каталог" }); },
    );
  }, [searchId]);

  return (
    <Window title="Додати до листа очікування" onClose={onClose}>
      <Body state={state} onChoose={(work) => { add(searchId, work, setState); }} onClose={onClose} />
    </Window>
  );
}

function Body({ state, onChoose, onClose }: { state: State; onChoose: (work: Work) => void; onClose: () => void }) {
  if (state.kind === "loading") return <p role="status" className="text-muted">Завантаження…</p>;
  if (state.kind === "done") return <p role="status">{state.text}</p>;
  if (state.kind === "error") return <p role="alert" className="text-danger">{state.text}</p>;
  const { proposal } = state;
  if (proposal.status === "unknown" || proposal.status === "catalog_down") return <p role="alert" className="text-danger">{proposal.message}</p>;
  if (proposal.status === "choose") {
    return (
      <div className="grid gap-4">
        <p>Точного збігу нема. Який твір чекаємо?</p>
        <div className="flex flex-wrap gap-2">
          {proposal.options.map((work) => (
            <Button key={`${work.kind}${String(work.tmdb_id)}`} onClick={() => { onChoose(work); }}>{named(work)}</Button>
          ))}
          <Button variant="ghost" onClick={onClose}>Жоден</Button>
        </div>
      </div>
    );
  }
  const { work, season } = proposal;
  return (
    <div className="grid gap-4">
      <p>{named(work)}</p>
      {season !== null && <p>{`Чекаємо сезон ${String(season)}`}</p>}
      <p>{work.kind === "movie" ? "Це той фільм?" : "Це той серіал?"}</p>
      <div className="flex gap-2">
        <Button variant="primary" onClick={() => { onChoose(work); }}>Так</Button>
        <Button variant="ghost" onClick={onClose}>Ні</Button>
      </div>
    </div>
  );
}
