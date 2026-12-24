import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router";

import { Button } from "../ui/Button";
import { Window } from "../ui/Window";
import { loadSearch } from "./api";
import { Results } from "./Results";
import type { SearchView } from "./types";

const POLL_MS = 2000; // доки пошук іде, питаємо стан раз на 2 с
const GONE = "Пошук застарів або не знайдений. Повтори пошук.";

type State = { kind: "loading" } | { kind: "error" } | { kind: "gone" } | { kind: "view"; view: SearchView };

// `/search/<id>`: адреса несе пошук, тож оновлення сторінки його не губить.
export function SearchPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let shown = false; // пошук уже на екрані й ще йде
    const load = () => {
      loadSearch(id, controller.signal).then(
        (view) => {
          if (view === null) {
            setState({ kind: "gone" });
            return;
          }
          shown = true;
          setState({ kind: "view", view });
          if (view.status === "searching" || view.status === "checking") timer = setTimeout(load, POLL_MS);
        },
        () => {
          if (controller.signal.aborted) return;
          // Збій одного опитування не гасить результати: питаємо далі.
          if (shown) timer = setTimeout(load, POLL_MS);
          else setState({ kind: "error" });
        },
      );
    };
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [id, attempt]);

  const title = state.kind === "view" ? `${state.view.title}${state.view.year === null ? "" : ` (${String(state.view.year)})`}` : "Пошук у мережі";
  return (
    <section aria-labelledby="section-title" className="px-8 py-8">
      <h1 id="section-title" className="font-heading text-3xl font-light">Пошук у мережі</h1>
      <Window title={title} onClose={() => { void navigate("/"); }}>
        {state.kind === "loading" && <p role="status" className="text-muted">Завантаження…</p>}
        {state.kind === "gone" && <p role="status">{GONE}</p>}
        {state.kind === "error" && (
          <div role="alert" className="flex items-center gap-4 text-danger">
            <p>Не вдалося завантажити. Перевір, що slate працює, і спробуй ще раз.</p>
            <Button onClick={() => { setAttempt(attempt + 1); }}>Повторити</Button>
          </div>
        )}
        {state.kind === "view" && <Results view={state.view} />}
      </Window>
    </section>
  );
}
