import * as fmt from "./format";
import type { TitleCard } from "./types";

const NOTES = {
  outside: "Додано поза slate: історії додавань нема.",
  watched: "Лише переглянуто: тайтл не додавали через slate.",
  slate: "Додавань нема.",
  found: "Знайдено з листа очікування: поки не додано.",
} as const;

// Коли, хто, звідки й яким способом додав тайтл; додане поза slate чи лише переглянуте каже про це.
export function HistoryTab({ card }: { card: TitleCard }) {
  if (card.history.length === 0) return <p>{NOTES[card.origin]}</p>;
  return (
    <table className="w-full text-left">
      <thead className="text-muted">
        <tr>
          <th scope="col" className="py-2 font-[450]">Дата</th>
          <th scope="col" className="py-2 font-[450]">Автор</th>
          <th scope="col" className="py-2 font-[450]">Канал</th>
          <th scope="col" className="py-2 font-[450]">Спосіб</th>
        </tr>
      </thead>
      <tbody>
        {card.history.map((item, index) => (
          <tr key={index} className="border-t border-line">
            <td className="py-2"><time dateTime={item.at}>{fmt.moment(item.at)}</time></td>
            <td className="py-2">{item.who ?? fmt.UNKNOWN}</td>
            <td className="py-2">{fmt.channel(item.channel)}</td>
            <td className="py-2">{item.method === "download" ? "Скачування" : "Стрім"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
