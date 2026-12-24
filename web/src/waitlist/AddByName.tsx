import { useState } from "react";

import { Button } from "../ui/Button";
import { Field } from "../ui/Field";
import { addWork, loadProposal } from "./api";
import type { Proposal, WaitWork } from "./types";

const named = (work: WaitWork) => (work.year === null ? work.title : `${work.title} (${String(work.year)})`);

type State =
  | { kind: "idle" }
  | { kind: "asking" }
  | { kind: "proposal"; query: string; proposal: Extract<Proposal, { status: "confirm" | "choose" }> }
  | { kind: "done"; text: string }
  | { kind: "error"; text: string };

const reason = (error: unknown) => (error instanceof Error ? error.message : "Не вдалося виконати. Спробуй ще раз.");

// Додати за назвою: каталог питає, чи це той твір, і лише після «Так» чи вибраного варіанта запис лягає в лист.
export function AddByName({ onAdded }: { onAdded: () => void }) {
  const [query, setQuery] = useState("");
  const [state, setState] = useState<State>({ kind: "idle" });

  const ask = () => {
    const text = query.trim();
    if (text === "") return;
    setState({ kind: "asking" });
    loadProposal(text).then(
      (proposal) => {
        if (proposal.status === "confirm" || proposal.status === "choose") setState({ kind: "proposal", query: text, proposal });
        else setState({ kind: "error", text: proposal.message });
      },
      (error: unknown) => { setState({ kind: "error", text: reason(error) }); },
    );
  };

  const choose = (text: string, work: WaitWork) => {
    addWork(text, work).then(
      (result) => {
        if (result.status === "added") {
          setState({ kind: "done", text: "Додано в лист очікування" });
          setQuery("");
          onAdded();
        } else if (result.status === "already") setState({ kind: "done", text: "Цей твір уже чекаємо" });
        else setState({ kind: "error", text: result.message ?? "Каталог не відповідає — у лист не додано." });
      },
      (error: unknown) => { setState({ kind: "error", text: reason(error) }); },
    );
  };

  return (
    <div className="grid max-w-xl gap-4">
      <form
        className="flex items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          ask();
        }}
      >
        <div className="grow">
          <Field label="Назва" value={query} onChange={(event) => { setQuery(event.target.value); }} />
        </div>
        <Button type="submit" variant="primary" disabled={state.kind === "asking"}>Знайти</Button>
      </form>
      <Outcome state={state} onChoose={choose} onDismiss={() => { setState({ kind: "idle" }); }} />
    </div>
  );
}

function Outcome({ state, onChoose, onDismiss }: { state: State; onChoose: (query: string, work: WaitWork) => void; onDismiss: () => void }) {
  if (state.kind === "asking") return <p role="status" className="text-muted">Питаю каталог…</p>;
  if (state.kind === "done") return <p role="status">{state.text}</p>;
  if (state.kind === "error") return <p role="alert" className="text-danger">{state.text}</p>;
  if (state.kind !== "proposal") return null;
  const { proposal, query } = state;
  if (proposal.status === "choose") {
    return (
      <div className="grid gap-4">
        <p>Точного збігу нема. Який твір чекаємо?</p>
        <div className="flex flex-wrap gap-2">
          {proposal.options.map((work) => (
            <Button key={`${work.kind}${String(work.tmdb_id)}`} onClick={() => { onChoose(query, work); }}>{named(work)}</Button>
          ))}
          <Button variant="ghost" onClick={onDismiss}>Жоден</Button>
        </div>
      </div>
    );
  }
  const { work, season } = proposal;
  return (
    <div className="grid gap-2">
      <p>{named(work)}</p>
      {season !== null && <p>{`Чекаємо сезон ${String(season)}`}</p>}
      <p>{work.kind === "movie" ? "Це той фільм?" : "Це той серіал?"}</p>
      <div className="flex gap-2">
        <Button variant="primary" onClick={() => { onChoose(query, work); }}>Так</Button>
        <Button variant="ghost" onClick={onDismiss}>Ні</Button>
      </div>
    </div>
  );
}
