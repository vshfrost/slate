import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { POLL_MS } from "../poll";
import { dismissNotice, loadNotices, readNotices, type Notice, type NoticeList } from "./api";

export type Notices = {
  unread: number;
  items: Notice[];
  loaded: boolean; // список хоч раз прийшов від сервера
  failed: boolean; // останнє опитування не вдалося: сервер мовчить
  markRead: () => void;
  dismiss: (id: string) => void; // прибрати одне: зникає одразу, сервер дізнається слідом
  refresh: () => void; // одразу перепитати сервер: після дії сповіщення воно вже закрите
};

const EMPTY: NoticeList = { unread: 0, items: [] };

// Дзвіночок живий: опитує сервер, як стіна. `openSearch` — пошук, вікно якого відкрите зараз: «Пошук готовий»
// про нього людині вже не потрібен, тож сповіщення прибирається, а не лічиться.
export function useNotices(openSearch: string | null): Notices {
  const [list, setList] = useState<NoticeList>(EMPTY);
  const [gone, setGone] = useState<ReadonlySet<string>>(new Set());
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const sent = useRef(new Set<string>());

  const [version, setVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const load = () => {
      loadNotices(controller.signal).then(
        (fresh) => {
          setList(fresh);
          setLoaded(true);
          setFailed(false);
        },
        () => { if (!controller.signal.aborted) setFailed(true); }, // сервер мовчить: лишаємо, що було, і питаємо знову
      );
    };
    load();
    const timer = setInterval(() => { if (!document.hidden) load(); }, POLL_MS);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [version]);

  const covered = useCallback(
    (notice: Notice) => gone.has(notice.id) || (openSearch !== null && notice.kind === "search_ready" && notice.link?.id === openSearch),
    [gone, openSearch],
  );

  useEffect(() => {
    for (const notice of list.items) {
      if (!covered(notice) || sent.current.has(notice.id)) continue;
      sent.current.add(notice.id);
      dismissNotice(notice.id).then(
        () => { setGone((now) => new Set(now).add(notice.id)); },
        () => { sent.current.delete(notice.id); },
      );
    }
  }, [list, covered]);

  const items = useMemo(() => list.items.filter((notice) => !covered(notice)), [list, covered]);
  const hiddenUnread = list.items.filter((notice) => notice.unread && covered(notice)).length;

  const markRead = useCallback(() => {
    readNotices().then(
      () => { setList((now) => ({ unread: 0, items: now.items.map((notice) => ({ ...notice, unread: false })) })); },
      () => undefined,
    );
  }, []);

  const dismiss = useCallback((id: string) => { setGone((now) => new Set(now).add(id)); }, []);

  const refresh = useCallback(() => { setVersion((now) => now + 1); }, []);

  return { unread: Math.max(0, list.unread - hiddenUnread), items, loaded, failed, markRead, dismiss, refresh };
}
