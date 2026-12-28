import { Button } from "../ui/Button";
import type { Season } from "./seasons";

// Сезони колекції: один натиск — інший сезон. Назва кнопки «Сезон N», на екрані — номер.
export function SeasonKeys({ seasons, current, onPick }: { seasons: Season[]; current: number; onPick: (number: number) => void }) {
  return (
    <div role="group" aria-label="Сезони" className="title-seasons">
      <span aria-hidden="true" className="title-label">Сезон</span>
      {seasons.map(({ number }) => (
        <Button
          key={number}
          aria-pressed={number === current}
          aria-label={`Сезон ${String(number)}`}
          className="title-key tabular-nums"
          onClick={() => { onPick(number); }}
        >
          {String(number).padStart(2, "0")}
        </Button>
      ))}
    </div>
  );
}
