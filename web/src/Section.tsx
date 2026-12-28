import { useEffect, useState, type ReactNode } from "react";

import { loadSection, type Loaded } from "./api";
import { Button } from "./ui/Button";
import { EmptyState } from "./ui/EmptyState";

type State = { kind: "loading" } | { kind: "error" } | Loaded;

type Render = (data: unknown) => ReactNode;

// Розділ: заголовок і вміст з API. Вміст розділів — окремі задачі; тут лише стани.
// `render` малює готові дані; без нього розділ показує лише, що дані є.
export function Section({ title, path, render }: { title: string; path: string; render?: Render }) {
  const [attempt, setAttempt] = useState(0);
  return (
    <section aria-labelledby="section-title" className="page-top pb-8 section-gutter">
      <h1 id="section-title" className="font-heading section-title">
        {title}
      </h1>
      {/* key: повтор перемонтовує завантаження, без ручного скидання стану. */}
      <SectionData key={`${path}#${String(attempt)}`} path={path} render={render} retry={() => { setAttempt(attempt + 1); }} />
    </section>
  );
}

function SectionData({ path, render, retry }: { path: string; render: Render | undefined; retry: () => void }) {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    loadSection(path, controller.signal).then(
      (loaded) => { setState(loaded); },
      () => { if (!controller.signal.aborted) setState({ kind: "error" }); },
    );
    return () => { controller.abort(); };
  }, [path]);

  return <div className="mt-6">{body(state, retry, render)}</div>;
}

function body(state: State, retry: () => void, render: Render | undefined): ReactNode {
  switch (state.kind) {
    case "loading":
      return <EmptyState>Завантаження…</EmptyState>;
    case "empty":
      return <EmptyState>Тут поки нічого немає</EmptyState>;
    case "ready":
      if (render) return render(state.data);
      return (
        <EmptyState>
          {Array.isArray(state.data) ? `Записів: ${String(state.data.length)}` : "Дані завантажено"}
        </EmptyState>
      );
    case "error":
      return (
        <div role="alert" className="flex items-center gap-4 text-danger">
          <p>Не вдалося завантажити. Перевір, що slate працює, і спробуй ще раз.</p>
          <Button onClick={retry}>Повторити</Button>
        </div>
      );
  }
}
