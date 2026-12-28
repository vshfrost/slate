import { useState } from "react";

import { Button } from "../ui/Button";
import * as fmt from "./format";
import type { HistoryRelease, PlayGroup, PlayView, TitleCard } from "./types";

const NOTES = {
  outside: "Додано поза slate: історії додавань нема.",
  watched: "Лише переглянуто: тайтл не додавали через slate.",
  slate: "Додавань нема.",
  found: "Знайдено з листа очікування: поки не додано.",
} as const;

const versionName = (group: PlayGroup): string => (group.version === null ? "Версія невідома" : `${group.version.name} · ${group.version.quality}`);

const keyOf = (group: PlayGroup): string => group.version?.hash ?? "unknown";

const viewLine = (view: PlayView): string => {
  const when = fmt.moment(view.at);
  if (view.season === null) return when;
  return `${when} · сезон ${String(view.season)}${view.episode === null ? "" : `, серія ${String(view.episode)}`}`;
};

// Відомі дані роздачі одним рядком; невідоме пропущено.
const releaseFacts = (release: HistoryRelease): string =>
  [
    release.quality,
    release.size === null ? null : fmt.size(release.size),
    release.tracker,
    release.seeders === null ? null : `сіди: ${String(release.seeders)}`,
    release.audio_languages === null ? null : `мови: ${release.audio_languages.join(", ")}`,
  ]
    .filter((part) => part !== null)
    .join(" · ");

// Коли, хто, звідки й яким способом додав тайтл і яку роздачу; перегляди за версіями. Додане поза slate чи лише переглянуте каже про це.
export function HistoryTab({ card }: { card: TitleCard }) {
  return (
    <div className="grid gap-6">
      <section aria-label="Додавання">
        <Additions card={card} />
      </section>
      <section aria-label="Перегляди" className="grid gap-3">
        <Views groups={card.plays} />
      </section>
    </div>
  );
}

function Additions({ card }: { card: TitleCard }) {
  if (card.history.length === 0) return <p>{NOTES[card.origin]}</p>;
  return (
    <table aria-label="Додавання" className="w-full text-left">
      <thead className="text-muted">
        <tr>
          <th scope="col" className="py-2 font-[450]">Дата</th>
          <th scope="col" className="py-2 font-[450]">Автор</th>
          <th scope="col" className="py-2 font-[450]">Канал</th>
          <th scope="col" className="py-2 font-[450]">Спосіб</th>
        </tr>
      </thead>
      {card.history.map((item, index) => (
        <tbody key={index} className="border-t border-line">
          <tr>
            <td className="py-2"><time dateTime={item.at}>{fmt.moment(item.at)}</time></td>
            <td className="py-2">{item.who ?? fmt.UNKNOWN}</td>
            <td className="py-2">{fmt.channel(item.channel)}</td>
            <td className="py-2">{item.method === "download" ? "Скачування" : "Стрім"}</td>
          </tr>
          {item.release != null && (
            <tr>
              <td colSpan={4} className="pb-3 [overflow-wrap:anywhere]">
                {item.release.name !== null && <div>{item.release.name}</div>}
                <div className="text-muted">{releaseFacts(item.release)}</div>
              </td>
            </tr>
          )}
        </tbody>
      ))}
    </table>
  );
}

// Перемикач лише вибирає, чиї перегляди показати: версію на телевізорі він не міняє й нічого не шле.
function Views({ groups }: { groups: PlayGroup[] }) {
  // Вибір тримає ключ версії, а не місце: список оновлюється, поки людина дивиться.
  const [picked, setPicked] = useState<string | null>(null);
  const group = groups.find((item) => keyOf(item) === picked) ?? groups[0];
  if (group === undefined) return <p>Переглядів ще не було</p>;
  return (
    <>
      <div role="group" aria-label="Версія перегляду" className="flex flex-wrap gap-2">
        {groups.map((item) => (
          <Button key={keyOf(item)} variant={item === group ? "primary" : "secondary"} aria-pressed={item === group} onClick={() => { setPicked(keyOf(item)); }}>
            {versionName(item)}
          </Button>
        ))}
      </div>
      {group.version !== null && (
        <p className="text-muted">{group.version.replaced ? "Замінена: на телевізорі її нема" : "Зараз на телевізорі"}</p>
      )}
      <ul aria-label="Перегляди" className="grid gap-1">
        {group.views.map((view, index) => (
          <li key={index}><time dateTime={view.at}>{viewLine(view)}</time></li>
        ))}
      </ul>
    </>
  );
}
