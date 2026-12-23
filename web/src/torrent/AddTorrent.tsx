import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "../ui/Button";
import { Edge } from "./Edge";
import { TorrentWindow } from "./TorrentWindow";

type Session = { key: number; file: File; skipped: number };

const hasFiles = (event: DragEvent) => Array.from(event.dataTransfer?.types ?? []).includes("Files");

// Додавання .torrent: файл приймає вся сторінка, а плюс у меню відкриває те саме вікно з «Вибрати файл».
// `requested` — плюс натиснуто; `onDismiss` — вікно закрито чи файл узято.
export function AddTorrent({ requested, onDismiss }: { requested: boolean; onDismiss: () => void }) {
  const [dragging, setDragging] = useState(false);
  const [session, setSession] = useState<Session | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const pick = useRef<HTMLButtonElement>(null);
  const dismiss = useRef(onDismiss);
  const zone = requested || dragging;

  useEffect(() => {
    dismiss.current = onDismiss;
  });

  const take = useCallback((files: File[]) => {
    const [first] = files;
    setDragging(false);
    dismiss.current();
    if (first !== undefined) setSession((old) => ({ key: (old?.key ?? 0) + 1, file: first, skipped: files.length - 1 }));
  }, []);

  useEffect(() => {
    const enter = (event: DragEvent) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      setDragging(true);
    };
    const leave = (event: DragEvent) => {
      if (hasFiles(event) && !(event.relatedTarget instanceof Node)) setDragging(false);
    };
    const drop = (event: DragEvent) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      take(Array.from(event.dataTransfer?.files ?? []));
    };
    window.addEventListener("dragenter", enter);
    window.addEventListener("dragover", enter);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", drop);
    return () => {
      window.removeEventListener("dragenter", enter);
      window.removeEventListener("dragover", enter);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", drop);
    };
  }, [take]);

  useEffect(() => {
    if (!zone) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setDragging(false);
      dismiss.current();
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); };
  }, [zone]);

  useEffect(() => {
    if (requested) pick.current?.focus();
  }, [requested]);

  const close = () => {
    setDragging(false);
    onDismiss();
  };

  return (
    <>
      <input ref={input} type="file" accept=".torrent" hidden aria-label="Файл .torrent"
        onChange={(event) => {
          take(Array.from(event.target.files ?? []));
          event.target.value = "";
        }} />
      {zone && (
        <>
          <Edge />
          <div className="dropzone fixed inset-0 z-30 grid place-items-center pr-menu">
            <div role="dialog" aria-label="Додати роздачу" className="dropzone-sheet grid justify-items-center gap-4">
              <h2 className="text-xl">Відпустіть .torrent будь-де</h2>
              <div className="flex flex-wrap justify-center gap-2">
                <Button ref={pick} variant="primary" onClick={() => { input.current?.click(); }}>Вибрати файл</Button>
                <Button variant="ghost" onClick={close}>Скасувати</Button>
              </div>
            </div>
          </div>
        </>
      )}
      {session !== null && <TorrentWindow key={session.key} file={session.file} skipped={session.skipped} onClose={() => { setSession(null); }} />}
    </>
  );
}
