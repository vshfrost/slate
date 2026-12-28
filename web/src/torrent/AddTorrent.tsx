import { useCallback, useEffect, useLayoutEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";

import { Edge } from "./Edge";
import "./torrent.css";

const hasFiles = (event: DragEvent) => Array.from(event.dataTransfer?.types ?? []).includes("Files");

// Вікно, що вже відкрите, файл не приймає.
const blocked = () => document.querySelector('[aria-modal="true"]') !== null;

// Файл, скинутий будь-де, відкриває екран «Додати роздачу»; поки його тягнуть — накладка й контур по краю.
export function AddTorrent() {
  const [dragging, setDragging] = useState(false);
  const navigate = useNavigate();
  const { pathname } = useLocation();

  const open = useCallback((files: File[]) => {
    void navigate("/add", { state: { files }, replace: pathname === "/add" });
  }, [navigate, pathname]);

  useEffect(() => {
    const enter = (event: DragEvent) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      if (!blocked()) setDragging(true);
    };
    const leave = (event: DragEvent) => {
      if (hasFiles(event) && !(event.relatedTarget instanceof Node)) setDragging(false);
    };
    const drop = (event: DragEvent) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      setDragging(false);
      const files = Array.from(event.dataTransfer?.files ?? []);
      if (files.length === 0 || blocked()) return;
      open(files);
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
  }, [open]);

  // useLayoutEffect: слухач уже є, коли накладка з'являється, і Escape одразу після неї не губиться.
  useLayoutEffect(() => {
    if (!dragging) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDragging(false);
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); };
  }, [dragging]);

  return (
    <>
      {dragging && (
        <>
          <Edge />
          <div className="dropzone fixed inset-0 z-30 grid place-items-center">
            <div role="dialog" aria-label="Додати роздачу" className="dropzone-sheet grid justify-items-center gap-4">
              <h2 className="text-xl">Відпустіть .torrent будь-де</h2>
            </div>
          </div>
        </>
      )}
    </>
  );
}
