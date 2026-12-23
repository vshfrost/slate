import { useState, type SubmitEvent } from "react";
import { useNavigate } from "react-router";

import { Button } from "../ui/Button";
import { Field } from "../ui/Field";
import { Window } from "../ui/Window";
import { startSearch } from "./api";

// Лупа в меню: поле й «Знайти в мережі». Саме введення тексту нічого не питає в мережі:
// пошук іде кнопкою чи Enter.
export function SearchPanel({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | undefined>();
  const [busy, setBusy] = useState(false);
  const empty = query.trim() === "";

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (empty || busy) return;
    setBusy(true);
    setError(undefined);
    startSearch(query.trim()).then(
      (id) => {
        onClose();
        void navigate(`/search/${encodeURIComponent(id)}`);
      },
      (failure: unknown) => {
        setBusy(false);
        setError(failure instanceof Error ? failure.message : "Не вдалося почати пошук");
      },
    );
  };

  return (
    <Window title="Пошук" onClose={onClose}>
      <form onSubmit={submit} className="grid gap-4">
        <Field label="Що шукати" data-autofocus value={query} error={error} autoComplete="off"
          onChange={(event) => { setQuery(event.target.value); }} />
        <Button type="submit" variant="primary" disabled={empty || busy}>Знайти в мережі</Button>
      </form>
    </Window>
  );
}
