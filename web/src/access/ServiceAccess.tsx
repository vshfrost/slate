import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

// Доступ до сервісу з борди (docs/prowlarr-board.md, docs/qbittorrent-board.md): натискання в кабінеті відкриває вкладку
// сервісу, а борда, поки вкладка відкрита, подає сигнал `PUT` — без нього сервер сам закриє доступ за 3 хв. Вкладку
// закрито — `DELETE` одразу. Стан живе над розділами (Layout), тож закритий кабінет сигналу не зупиняє. Кожен сервіс має
// свій стан: закриття однієї вкладки іншу не чіпає.
// Як часто дивимось, чи закрили вкладку: доступ закривається до 10 с.
export const WATCH_MS = 2000;
// Як часто шлемо сигнал; фонові вкладки браузер сповільнює до разу на хвилину, а сервер чекає 3 хв.
export const SIGNAL_MS = 10_000;

const BLOCKED = "Браузер не дав відкрити нову вкладку. Дозвольте її для цієї адреси й спробуйте ще раз.";

type Access = { open: () => void; error: string | null };

export type Service = {
  /** Адреса доступу на сервері: `/board/<сервіс>/access`. */
  access: string;
  /** Назва в текстах для людини. */
  name: string;
};

async function refusal(response: Response, failed: string): Promise<string> {
  try {
    const body = (await response.json()) as { message?: unknown };
    return typeof body.message === "string" && body.message !== "" ? body.message : failed;
  } catch {
    return failed;
  }
}

export function createServiceAccess({ access: ACCESS, name }: Service) {
  const FAILED = `Не вдалося відкрити ${name}. Спробуйте ще раз.`;
  const CLOSED = `Доступ до ${name} закрито. Натисніть ще раз.`;
  const Context = createContext<Access | null>(null);

  function useService(): Access {
    const access = useContext(Context);
    if (access === null) throw new Error(`Доступ до ${name} не змонтовано`);
    return access;
  }

  function Provider({ children }: { children: ReactNode }) {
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
            fail(await refusal(response, FAILED));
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

  return { Provider, useService };
}
