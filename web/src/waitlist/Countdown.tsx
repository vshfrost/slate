import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";

import { Icon } from "../icons/Icon";
import "./waitlist.css";

export const DAY = 24 * 3600 * 1000;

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

const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString();

// «Сьогодні о 03:30», «Завтра о 09:00», далі — дата.
export function formatWhen(next: string, now: number): string {
  const at = new Date(next);
  const today = new Date(now);
  const tomorrow = new Date(now + DAY);
  const day = sameDay(at, today) ? "Сьогодні" : sameDay(at, tomorrow) ? "Завтра" : at.toLocaleDateString("uk-UA", { day: "numeric", month: "long" });
  return `${day} о ${at.toLocaleTimeString("uk-UA", { hour: "2-digit", minute: "2-digit", hour12: false })}`;
}

// Скільки лишилось до наступної перевірки за розкладом кабінету; невідомо — `null`.
export function useLeft(next: string | null): { left: number | null; now: number } {
  const now = useNow();
  const left = next === null ? null : Date.parse(next) - now;
  return { left: left === null || Number.isNaN(left) ? null : left, now };
}

// «Розклад перевірок ↗» над годинником відкриває розклад кабінету; сам годинник — «До перевірки», цифри, день і час.
// Час невідомий — лише посилання, без годинника.
export function Countdown({ next }: { next: string | null }) {
  const { left, now } = useLeft(next);
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const open = () => { void navigate("/account", { state: { settings: "Розклад", from: `${pathname}${search}` } }); };
  return (
    <div className="wait-clock">
      <button type="button" className="wait-schedule" onClick={open}>
        Розклад перевірок <Icon name="arrow-up-right" size={18} />
      </button>
      {left !== null && next !== null && (
        <div data-clock="">
          <span data-caption="" className="wait-small">До перевірки</span>
          <span data-timer="" className="wait-timer">{formatLeft(left)}</span>
          <span data-when="" className="wait-small">{formatWhen(next, now)}</span>
        </div>
      )}
    </div>
  );
}
