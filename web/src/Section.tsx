import { useEffect, useState, type ReactNode } from "react";

import { loadSection, type Loaded } from "./api";

type State = { kind: "loading" } | { kind: "error" } | Loaded;

// Розділ: заголовок і вміст з API. Вміст розділів — окремі задачі; тут лише стани.
export function Section({ title, path }: { title: string; path: string }) {
  const [attempt, setAttempt] = useState(0);
  return (
    <section aria-labelledby="section-title" className="px-8 py-8">
      <h1 id="section-title" className="font-heading text-3xl font-light">
        {title}
      </h1>
      {/* key: повтор перемонтовує завантаження, без ручного скидання стану. */}
      <SectionData key={`${path}#${String(attempt)}`} path={path} retry={() => { setAttempt(attempt + 1); }} />
    </section>
  );
}

function SectionData({ path, retry }: { path: string; retry: () => void }) {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    loadSection(path, controller.signal).then(
      (loaded) => { setState(loaded); },
      () => { if (!controller.signal.aborted) setState({ kind: "error" }); },
    );
    return () => { controller.abort(); };
  }, [path]);

  return <div className="mt-6">{body(state, retry)}</div>;
}

function body(state: State, retry: () => void): ReactNode {
  switch (state.kind) {
    case "loading":
      return <p role="status" className="text-muted">Завантаження…</p>;
    case "empty":
      return <p role="status" className="text-muted">Тут поки нічого немає</p>;
    case "ready":
      return (
        <p role="status">
          {Array.isArray(state.data) ? `Записів: ${String(state.data.length)}` : "Дані завантажено"}
        </p>
      );
    case "error":
      return (
        <div role="alert" className="flex items-center gap-4 text-danger">
          <p>Не вдалося завантажити. Перевір, що slate працює, і спробуй ще раз.</p>
          <button type="button" onClick={retry} className="min-h-11 rounded-full border border-line px-6 font-medium text-text">
            Повторити
          </button>
        </div>
      );
  }
}
