import { useLayoutEffect, useRef } from "react";

const INSET = 9;

// Замкнений контур по краю екрана: хвиля вздовж кожної сторони, що стихає до кутів. `t` — секунди.
export function contour(w: number, h: number, t: number): string {
  const r = Math.min(32, w / 6, h / 6);
  let d = `M ${String(r)} ${String(INSET)}`;
  const side = (length: number, index: number) => {
    const n = Math.max(8, Math.ceil(length / 32));
    const point = (x: number, y: number) =>
      [[r + x, y], [w - y, r + x], [w - r - x, h - y], [y, h - r - x]][index]?.map((v) => v.toFixed(2)).join(" ") ?? "";
    const wave = (x: number) => {
      const u = x / length;
      return INSET + Math.sin(Math.PI * u) ** 2 * (5.2 * Math.sin(x / 64 - t * 0.95 + index * 1.6) + 1.95 * Math.sin(x / 43 + t * 0.57 + index));
    };
    const slope = (x: number) => (wave(x + 0.1) - wave(x - 0.1)) * 5;
    for (let i = 1; i <= n; i += 1) {
      const a = (length * (i - 1)) / n;
      const b = (length * i) / n;
      const k = (b - a) / 3;
      d += ` C ${point(a + k, wave(a) + k * slope(a))} ${point(b - k, wave(b) - k * slope(b))} ${point(b, wave(b))}`;
    }
  };
  side(w - 2 * r, 0);
  d += ` Q ${String(w - INSET)} ${String(INSET)} ${String(w - INSET)} ${String(r)}`;
  side(h - 2 * r, 1);
  d += ` Q ${String(w - INSET)} ${String(h - INSET)} ${String(w - r)} ${String(h - INSET)}`;
  side(w - 2 * r, 2);
  d += ` Q ${String(INSET)} ${String(h - INSET)} ${String(INSET)} ${String(h - r)}`;
  side(h - 2 * r, 3);
  return `${d} Q ${String(INSET)} ${String(INSET)} ${String(r)} ${String(INSET)} Z`;
}

const calm = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

// Контур по краю екрана, поки файл приймають. Зі зменшенням руху малюється раз і стоїть:
// правило CSS анімацію з JS не вимикає, тож перевіряємо тут.
export function Edge() {
  const path = useRef<SVGPathElement>(null);

  useLayoutEffect(() => {
    const draw = (time: number) => {
      path.current?.setAttribute("d", contour(window.innerWidth, window.innerHeight, time / 1000));
    };
    draw(0);
    if (calm()) {
      const redraw = () => { draw(0); };
      window.addEventListener("resize", redraw);
      return () => { window.removeEventListener("resize", redraw); };
    }
    let frame = requestAnimationFrame(function tick(time) {
      draw(time);
      frame = requestAnimationFrame(tick);
    });
    return () => { cancelAnimationFrame(frame); };
  }, []);

  return (
    <svg data-testid="edge" aria-hidden="true" className="pointer-events-none fixed inset-0 z-40 size-full drop-shadow-[0_0_3px_#268cffcc]">
      <defs>
        <linearGradient id="edge-beam" x1="0%" y1="10%" x2="100%" y2="90%">
          <stop stopColor="#90faff" />
          <stop offset=".18" stopColor="#277aff" />
          <stop offset=".38" stopColor="#aeeeff" />
          <stop offset=".55" stopColor="#4c68ff" />
          <stop offset=".77" stopColor="#52e6ff" />
          <stop offset="1" stopColor="#487bff" />
        </linearGradient>
      </defs>
      <path ref={path} fill="none" stroke="url(#edge-beam)" strokeWidth="1.25" strokeLinejoin="round" />
    </svg>
  );
}
