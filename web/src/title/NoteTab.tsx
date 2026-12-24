import { useId, useState } from "react";

import { Button } from "../ui/Button";
import { Window } from "../ui/Window";
import { loadNote, saveNote } from "./noteApi";
import type { Note } from "./types";

const SAVED = "Спільну нотатку збережено";
const ERASED = "Нотатку стерто";
const NOT_SAVED = "Не вдалося зберегти нотатку. Спробуй ще раз.";

type Dialog = { kind: "erase" } | { kind: "conflict"; theirs: Note; mine: string };

// Одна спільна нотатка тайтла. Збереження несе ревізію, яку людина бачила: якщо нотатку вже змінили, показуємо
// обидва тексти й перезаписуємо лише після підтвердження. Стирання теж питає підтвердження.
export function NoteTab({ id, note }: { id: string; note: Note }) {
  const fieldId = useId();
  const [saved, setSaved] = useState(note);
  const [draft, setDraft] = useState(note.text);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; failed: boolean } | null>(null);
  const [dialog, setDialog] = useState<Dialog | null>(null);

  const write = async (text: string, revision: number, done: string) => {
    setBusy(true);
    const result = await saveNote(id, text, revision);
    setBusy(false);
    setDialog(null);
    if (result.kind === "saved") {
      setSaved(result.note);
      setDraft(result.note.text);
      setMessage({ text: done, failed: false });
      return;
    }
    if (result.kind === "changed") {
      const theirs = await loadNote(id);
      if (theirs !== null) {
        setDialog({ kind: "conflict", theirs, mine: text });
        return;
      }
    }
    setMessage({ text: NOT_SAVED, failed: true });
  };

  const keepTheirs = (theirs: Note) => {
    setSaved(theirs);
    setDraft(theirs.text);
    setDialog(null);
    setMessage(null);
  };

  return (
    <form onSubmit={(event) => { event.preventDefault(); void write(draft.trim(), saved.revision, SAVED); }} className="grid gap-4">
      <label htmlFor={fieldId} className="text-muted">Спільна нотатка</label>
      <textarea id={fieldId} rows={4} maxLength={4000} className="field" placeholder="Додайте нотатку" value={draft}
        onChange={(event) => { setDraft(event.target.value); setMessage(null); }} />
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" variant="primary" disabled={busy || draft.trim() === saved.text}>Зберегти</Button>
        <Button variant="danger" disabled={busy || saved.text === ""} onClick={() => { setDialog({ kind: "erase" }); }}>Стерти</Button>
        {message !== null && (message.failed
          ? <p role="alert" className="text-danger">{message.text}</p>
          : <p role="status" className="text-muted">{message.text}</p>)}
      </div>
      {dialog?.kind === "erase" && (
        <Window title="Стерти спільну нотатку?" onClose={() => { setDialog(null); }}>
          <p className="text-muted">Її бачать усі, хто користується slate.</p>
          <div className="mt-6 flex gap-3">
            <Button variant="danger" onClick={() => { void write("", saved.revision, ERASED); }}>Стерти</Button>
            <Button onClick={() => { setDialog(null); }}>Скасувати</Button>
          </div>
        </Window>
      )}
      {dialog?.kind === "conflict" && (
        <Window title="Нотатка вже змінилася" onClose={() => { keepTheirs(dialog.theirs); }}>
          <p>Новий текст — «{dialog.theirs.text}»</p>
          <p className="mt-2">Ваш текст — «{dialog.mine}»</p>
          <p className="mt-2 text-muted">Зберегти ваш варіант?</p>
          <div className="mt-6 flex gap-3">
            <Button variant="primary" onClick={() => { void write(dialog.mine, dialog.theirs.revision, dialog.mine === "" ? ERASED : SAVED); }}>Зберегти мій</Button>
            <Button onClick={() => { keepTheirs(dialog.theirs); }}>Лишити новий</Button>
          </div>
        </Window>
      )}
    </form>
  );
}
