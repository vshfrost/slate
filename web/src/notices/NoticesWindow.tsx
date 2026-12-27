import { useEffect, useState } from "react";
import { useNavigate } from "react-router";

import { EmptyState } from "../ui/EmptyState";
import { Window } from "../ui/Window";
import { KIND_LABEL, pathOf, type Notice } from "./api";
import type { Notices } from "./useNotices";

const when = (iso: string) => new Date(iso).toLocaleString("uk-UA", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });

// Вікно дзвіночка: відкрив — усе прочитано, але нові в цьому вікні лишаються позначені, доки його не закрито.
export function NoticesWindow({ notices, onClose }: { notices: Notices; onClose: () => void }) {
  const navigate = useNavigate();
  const [fresh, setFresh] = useState<ReadonlySet<string>>(new Set());
  const { items, unread, markRead } = notices;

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
