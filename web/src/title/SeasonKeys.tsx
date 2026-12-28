import { Button } from "../ui/Button";
import type { Season } from "./seasons";

// Сезони колекції: один натиск — інший сезон. Назва кнопки «Сезон N», на екрані — номер.
export function SeasonKeys({ seasons, current, onPick }: { seasons: Season[]; current: number; onPick: (number: number) => void }) {
  return (
    <div role="group" aria-label="Сезони" className="mt-5 flex flex-wrap items-center gap-2">
      {seasons.map(({ number }) => (
        <Button
          key={number}
          variant={number === current ? "primary" : "secondary"}
          aria-pressed={number === current}
          aria-label={`Сезон ${String(number)}`}
          className="min-w-11 tabular-nums"
          onClick={() => { onPick(number); }}
        >
          {String(number).padStart(2, "0")}
        </Button>
      ))}
    </div>
  );
}
