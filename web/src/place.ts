import { useLayoutEffect, useRef } from "react";
import { useLocation } from "react-router";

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
