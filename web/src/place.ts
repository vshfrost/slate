import { useCallback, useLayoutEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router";

// Повернення на екран: що на ньому було, памʼятає вкладка під ключем запису історії (`location.key`).
// Переходами керує історія браузера, свого стека нема; перезавантаження сторінки все стирає.
const places = new Map<string, unknown>();
// Прокрутку відновлює сам екран, коли дані намальовано: браузерна спрацювала б раніше й збила б ту, яку запамʼятовуємо.
history.scrollRestoration = "manual";

const usePlaceKey = (screen: string) => `${screen} ${useLocation().key}`;

// Те, що екран `screen` запамʼятав для цього запису історії: з нього беруть початковий стан і скільки довантажити.
export function useSavedPlace(screen: string): unknown {
  return places.get(usePlaceKey(screen));
}

// `shown` — екран на виду, а його дані намальовано: тоді `restore` повертає запамʼятане, а `save` каже, що
// запамʼятати, коли його покидають.
export function useKeepPlace<T>(screen: string, shown: boolean, save: () => T, restore: (place: T) => void): void {
  const key = usePlaceKey(screen);
  const latest = useRef({ save, restore });
  useLayoutEffect(() => {
    latest.current = { save, restore };
  });
  useLayoutEffect(() => {
    if (!shown) return;
    const place = places.get(key) as T | undefined;
    if (place !== undefined) latest.current.restore(place);
    return () => { places.set(key, latest.current.save()); };
  }, [key, shown]);
}

const indexOf = (): number => (history.state as { idx?: number } | null)?.idx ?? 0;

// Записи історії, які ця сторінка бачила від завантаження: після оновлення в історії лишаються записи, яких вона не памʼятає.
const visited = new Set<number>();

// Позначає поточний запис історії баченим; викликає каркас борди.
export function useVisit(): void {
  const { key } = useLocation();
  useLayoutEffect(() => { visited.add(indexOf()); }, [key]);
}

// Чи є в цій вкладці куди ступити назад у межах борди: react-router нумерує записи історії (`idx`). У прямого
// посилання це 0, і заміна адреси (`replace`) номер не міняє, хоч `location.key` уже не "default".
// `seen` — лише на запис, який бачили від завантаження сторінки.
const hasPrevious = (seen: boolean): boolean => indexOf() > 0 && (!seen || visited.has(indexOf() - 1));

// «Закрити» й Esc — той самий крок, що й «Назад» браузера; коли назад нема куди — в колекцію.
// Налаштування після оновлення сторінки не знають, звідки їх відкрили: назад веде в колекцію.
export function useStepBack(): () => void {
  const navigate = useNavigate();
  const inSettings = useLocation().pathname.startsWith("/settings/");
  const stepping = useRef(false); // крок уже зроблено: другий клік не ступає ще раз
  return useCallback(() => {
    if (!hasPrevious(inSettings)) {
      void navigate("/");
      return;
    }
    if (stepping.current) return;
    stepping.current = true;
    window.addEventListener("popstate", () => { stepping.current = false; }, { once: true });
    void navigate(-1);
  }, [navigate, inSettings]);
}

// Поле введення: Esc у ньому сторінку не закриває.
const FIELD = "input:not([type=checkbox], [type=radio]), textarea, select, [contenteditable]";

// Esc на сторінці — крок назад. Вікно над нею закривається першим; утримана клавіша — один крок.
export function useEscapeBack(): void {
  const back = useStepBack();
  // useLayoutEffect: слухач уже є, коли сторінка з'являється, і Escape одразу після неї не губиться.
  useLayoutEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.repeat || document.querySelector('[role="dialog"]') !== null) return;
      if (event.target instanceof Element && event.target.closest(FIELD) !== null) return;
      back();
    };
    // capture — раніше за вікно: інакше воно могло б уже зникнути, і той самий Esc зробив би ще й крок.
    document.addEventListener("keydown", onKey, true);
    return () => { document.removeEventListener("keydown", onKey, true); };
  }, [back]);
}
