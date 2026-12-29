import type { CSSProperties } from "react";

import { DAY, useLeft } from "./Countdown";
import "./waitlist.css";

// Нитки хвиль: кожна — ціле число періодів на 500 одиниць, тож зсув на 500 повертає їх на місце без шва.
const CYCLES = [2, 3, 3, 4, 2];
const OPACITY = [1, 0.76, 0.55, 0.88, 0.62];
const SECONDS = [17, 23, 29, 19, 37];

const PATHS = CYCLES.map((cycles, i) => {
  const points: string[] = [];
  for (let n = 0; n <= 320; n++) {
    const u = n / 160;
    const y = 50 + (10 + i * 1.5) * Math.sin(2 * Math.PI * (cycles * u + i * 0.19)) + 8 * Math.cos(2 * Math.PI * (u - i * 0.2));
    points.push(`${n === 0 ? "M" : "L"}${(500 * u).toFixed(1)} ${y.toFixed(2)}`);
  }
  return points.join("");
});

// П'ять ниток хвиль; кольору й заливки не ставить — це робить обгортка (<g stroke=…>).
export function Threads() {
  return (
    <>
      {PATHS.map((d, i) => (
        <path key={d} d={d} opacity={OPACITY[i]} style={{ "--drift": `${String(SECONDS[i] ?? 20)}s`, "--way": i % 2 === 0 ? "normal" : "reverse" } as CSSProperties} />
      ))}
    </>
  );
}

// Хвилі під вступом на всю ширину: заповнення градієнтом спадає, чим ближче перевірка. Під «зменшення руху» вони стоять (styles.css).
export function Waves({ next }: { next: string | null }) {
  const { left } = useLeft(next);
  const level = left === null ? 0.5 : Math.min(1, Math.max(0, left / DAY));
  const threads = <Threads />;
  return (
    <div data-waves="" aria-hidden="true" className="waves">
      <svg viewBox="0 0 500 100" preserveAspectRatio="none" fill="none" aria-hidden="true">
        <defs>
          <linearGradient id="wait-violet" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="500" y2="0">
            <stop stopColor="#8444f4" />
            <stop offset="0.5" stopColor="#d5bbff" />
            <stop offset="1" stopColor="#9556ff" />
          </linearGradient>
          <clipPath id="wait-progress"><rect x="0" y="0" width={500 * level} height="100" /></clipPath>
        </defs>
        <g stroke="#84749c" opacity="0.46">{threads}</g>
        <g stroke="url(#wait-violet)" clipPath="url(#wait-progress)">{threads}</g>
      </svg>
    </div>
  );
}

// Хвилі без заповнення, що спадає, — під етапом на екрані «Додати роздачу»: усі нитки градієнтом.
export function Flow({ className = "" }: { className?: string }) {
  return (
    <div data-waves="" aria-hidden="true" className={`waves ${className}`}>
      <svg viewBox="0 0 500 100" preserveAspectRatio="none" fill="none" aria-hidden="true">
        <defs>
          <linearGradient id="flow-violet" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="500" y2="0">
            <stop stopColor="#8444f4" />
            <stop offset="0.5" stopColor="#d5bbff" />
            <stop offset="1" stopColor="#9556ff" />
          </linearGradient>
        </defs>
        <g stroke="url(#flow-violet)"><Threads /></g>
      </svg>
    </div>
  );
}
