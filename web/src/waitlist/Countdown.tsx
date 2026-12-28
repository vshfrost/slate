import { useEffect, useState, type CSSProperties } from "react";
import { useLocation, useNavigate } from "react-router";
import "./waitlist.css";

const DAY = 24 * 3600 * 1000;

function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => { setNow(Date.now()); }, 1000);
    return () => { clearInterval(timer); };
  }, []);
  return now;
}

const two = (n: number) => String(n).padStart(2, "0");

export function formatLeft(ms: number): string {
  const seconds = Math.max(0, Math.floor(ms / 1000));
  return `${two(Math.floor(seconds / 3600))}:${two(Math.floor((seconds % 3600) / 60))}:${two(seconds % 60)}`;
}

// Відлік до наступної перевірки за розкладом кабінету. Клік відкриває розклад. Час невідомий — кнопка без часу.
export function Countdown({ next }: { next: string | null }) {
  const now = useNow();
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const open = () => { void navigate("/account", { state: { settings: "Розклад", from: `${pathname}${search}` } }); };
  const left = next === null ? null : Date.parse(next) - now;
  return (
    <div className="grid gap-2">
      <button type="button" className="btn justify-self-start" onClick={open}>
        {left === null || Number.isNaN(left) ? "Розклад перевірок" : (
          <>
            До перевірки{" "}
            <span className="figure">{formatLeft(left)}</span>
          </>
        )}
      </button>
      <Waves level={left === null || Number.isNaN(left) ? 0.5 : Math.min(1, Math.max(0, left / DAY))} />
    </div>
  );
}

// Хвилі прикраса: заповнення спадає, чим ближче перевірка. Під «зменшення руху» вони стоять (див. styles.css).
function Waves({ level }: { level: number }) {
  return (
    <div data-waves="" aria-hidden="true" className="waves" style={{ "--level": String(level) } as CSSProperties}>
      <span />
      <span />
    </div>
  );
}
