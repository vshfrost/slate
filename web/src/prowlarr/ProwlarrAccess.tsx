import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

// Доступ до Prowlarr (docs/prowlarr-board.md): натискання в кабінеті відкриває вкладку Prowlarr, а борда, поки вкладка
// відкрита, подає сигнал `PUT` — без нього сервер сам закриє доступ за 3 хв. Вкладку закрито — `DELETE` одразу.
// Стан живе над розділами (Layout), тож закритий кабінет сигналу не зупиняє.
const ACCESS = "/board/prowlarr/access";
// Як часто дивимось, чи закрили вкладку: доступ закривається до 10 с.
export const WATCH_MS = 2000;
// Як часто шлемо сигнал; фонові вкладки браузер сповільнює до разу на хвилину, а сервер чекає 3 хв.
export const SIGNAL_MS = 10_000;

const FAILED = "Не вдалося відкрити Prowlarr. Спробуйте ще раз.";
const BLOCKED = "Браузер не дав відкрити нову вкладку. Дозвольте її для цієї адреси й спробуйте ще раз.";
const CLOSED = "Доступ до Prowlarr закрито. Натисніть ще раз.";

type Access = { open: () => void; error: string | null };

const Context = createContext<Access | null>(null);

export function useProwlarr(): Access {
  const access = useContext(Context);
  if (access === null) throw new Error("ProwlarrAccessProvider не змонтовано");
  return access;
}

async function refusal(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { message?: unknown };
    return typeof body.message === "string" && body.message !== "" ? body.message : FAILED;
  } catch {
    return FAILED;
  }
}

export function ProwlarrAccessProvider({ children }: { children: ReactNode }) {
  const [error, setError] = useState<string | null>(null);
  const tab = useRef<Window | null>(null);
  const timer = useRef<number | null>(null);

  const stop = useCallback(() => {
    if (timer.current !== null) window.clearInterval(timer.current);
    timer.current = null;
    tab.current = null;
  }, []);

  useEffect(() => stop, [stop]);

  const watch = useCallback(
    (opened: Window) => {
      let lastSignal = Date.now();
      timer.current = window.setInterval(() => {
        if (opened.closed) {
          stop();
          void fetch(ACCESS, { method: "DELETE" }).catch(() => undefined);
          return;
        }
        if (Date.now() - lastSignal < SIGNAL_MS) return;
        lastSignal = Date.now();
        fetch(ACCESS, { method: "PUT" }).then(
          (response) => {
            if (response.status !== 404) return;
            stop();
            setError(CLOSED);
          },
          // Сигнал не дійшов: наступний піде за 10 с, а сервер чекає 3 хв.
          () => undefined,
        );
      }, WATCH_MS);
    },
    [stop],
  );

  const open = useCallback(() => {
    if (tab.current !== null && !tab.current.closed) {
      tab.current.focus();
      return;
    }
    stop();
    setError(null);
    // Вкладку відкриваємо одразу в обробнику натискання: після `await` браузер вважав би її спливним вікном.
    const opened = window.open("", "_blank");
    if (opened === null) {
      setError(BLOCKED);
      return;
    }
    tab.current = opened;
    const fail = (text: string) => {
      stop();
      opened.close();
      setError(text);
    };
    fetch(ACCESS, { method: "POST" }).then(
      async (response) => {
        if (!response.ok) {
          fail(await refusal(response));
          return;
        }
        const { url } = (await response.json()) as { url: string };
        opened.location.href = url;
        watch(opened);
      },
      () => { fail(FAILED); },
    );
  }, [stop, watch]);

  const value = useMemo(() => ({ open, error }), [open, error]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
