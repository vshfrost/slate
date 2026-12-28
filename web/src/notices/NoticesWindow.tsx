import { useEffect, useState } from "react";
import { useNavigate } from "react-router";

import { EmptyState } from "../ui/EmptyState";
import { Window } from "../ui/Window";
import { Button } from "../ui/Button";
import { answerNotice, KIND_LABEL, pathOf, type Notice } from "./api";
import type { Notices } from "./useNotices";

const when = (iso: string) => new Date(iso).toLocaleString("uk-UA", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });

// Вікно дзвіночка: відкрив — усе прочитано, але нові в цьому вікні лишаються позначені, доки його не закрито.
export function NoticesWindow({ notices, onClose }: { notices: Notices; onClose: () => void }) {
  const navigate = useNavigate();
  const [fresh, setFresh] = useState<ReadonlySet<string>>(new Set());
  const [said, setSaid] = useState<Readonly<Record<string, string>>>({}); // відповідь сервера на дію: що вирішено чи чому ні
  const [busy, setBusy] = useState<string | null>(null);
  const { items, unread, markRead, refresh } = notices;

  // Нове запам'ятовуємо під час відображення: коли сервер скаже «прочитано», позначка лишається до закриття вікна.
  const unreadIds = items.filter((notice) => notice.unread).map((notice) => notice.id);
  if (unreadIds.some((id) => !fresh.has(id))) setFresh(new Set([...fresh, ...unreadIds]));

  useEffect(() => {
    if (unread > 0) markRead();
  }, [unread, markRead]);

  const open = (notice: Notice) => {
    if (notice.link === null) return;
    onClose();
    void navigate(pathOf(notice.link));
  };

  // Дія сповіщення: одна відповідь на питання для обох каналів. «Змінити умови» веде в лист очікування.
  const act = async (notice: Notice, action: string) => {
    setBusy(notice.id);
    try {
      const answer = await answerNotice(notice.id, action);
      if (answer.status === "info") {
        onClose();
        void navigate("/wait");
        return;
      }
      setSaid((now) => ({ ...now, [notice.id]: answer.text }));
      refresh();
    } catch {
      setSaid((now) => ({ ...now, [notice.id]: "Не вдалося виконати дію, спробуй ще раз" }));
    } finally {
      setBusy(null);
    }
  };

  return (
    <Window title="Сповіщення" onClose={onClose}>
      {items.length === 0 ? (
        <EmptyState>Сповіщень поки нема</EmptyState>
      ) : (
        <ul className="grid max-h-[60vh] gap-2 overflow-y-auto">
          {items.map((notice) => (
            <li key={notice.id}>
              {notice.link === null ? (
                <div className="notice grid gap-1 rounded-2xl px-4 py-3 text-left"><Body notice={notice} isNew={fresh.has(notice.id) || notice.unread} /></div>
              ) : (
                <button type="button" className="notice grid w-full gap-1 rounded-2xl px-4 py-3 text-left transition-colors hover:bg-line" onClick={() => { open(notice); }}>
                  <Body notice={notice} isNew={fresh.has(notice.id) || notice.unread} />
                </button>
              )}
              {(notice.actions ?? []).length > 0 && (
                <div className="flex flex-wrap gap-2 px-4 pb-3">
                  {(notice.actions ?? []).map((item) => (
                    <Button key={item.action} disabled={busy !== null} onClick={() => { void act(notice, item.action); }}>{item.label}</Button>
                  ))}
                </div>
              )}
              {said[notice.id] !== undefined && <p role="status" className="px-4 pb-3 text-sm text-muted">{said[notice.id]}</p>}
            </li>
          ))}
        </ul>
      )}
    </Window>
  );
}

function Body({ notice, isNew }: { notice: Notice; isNew: boolean }) {
  return (
    <>
      <span className="flex items-center gap-2 text-xs text-muted">
        <span>{KIND_LABEL[notice.kind]}</span>
        <time dateTime={notice.at}>{when(notice.at)}</time>
        {isNew && <span className="rounded-full bg-accent-light px-2 text-bg">Нове</span>}
      </span>
      <span className="font-semibold">{notice.title}</span>
      {notice.text !== "" && <span className="text-sm text-muted">{notice.text}</span>}
    </>
  );
}
