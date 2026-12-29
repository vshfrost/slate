import { Threads } from "../waitlist/Waves";
import "./search.css";

// Хвилі під полем, поки каталог відповідає: ті самі нитки, що на листі очікування, на всю довжину фіолетові.
// Під «зменшення руху» стоять (styles.css).
export function Flow() {
  return (
    <div data-waves="" aria-hidden="true" className="waves flow">
      <svg viewBox="0 0 500 100" preserveAspectRatio="none" fill="none" aria-hidden="true">
        <defs>
          <linearGradient id="search-violet" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="500" y2="0">
            <stop stopColor="#8444f4" />
            <stop offset="0.5" stopColor="#d5bbff" />
            <stop offset="1" stopColor="#9556ff" />
          </linearGradient>
        </defs>
        <g stroke="url(#search-violet)"><Threads /></g>
      </svg>
    </div>
  );
}
