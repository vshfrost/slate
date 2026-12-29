import { useEffect, useId, useState, type MouseEvent } from "react";
import { useNavigate } from "react-router";

import { Icon, type IconName } from "../icons/Icon";
import { Button } from "../ui/Button";
import { Window } from "../ui/Window";
import { answerNotice, KIND_LABEL, pathOf, type Notice, type NoticeKind, type NoticeLink } from "./api";
import type { Notices } from "./useNotices";
import "./notices.css";

const when = (iso: string) => new Date(iso).toLocaleString("uk-UA", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });

// Значок, коли постера нема: за видом сповіщення.
const KIND_ICON: Record<NoticeKind, IconName> = {
  downloaded: "download-simple",
  found: "clock",
  added: "check",
  episodes: "film-slate",
  remux: "arrows-clockwise",
  decided: "sparkle",
  add_failed: "warning",
  download_failed: "warning-circle",
  search_ready: "magnifying-glass",
};

const HOUR = 3_600_000;
const GROUPS = ["За останню годину", "За останню добу", "За тиждень", "Раніше"] as const;

// Група за віком сповіщення; «з майбутнього» (розбіжність годинників) — остання година.
function groupOf(at: string, now: number): (typeof GROUPS)[number] {
  const age = now - new Date(at).getTime();
  if (age < HOUR) return GROUPS[0];
  if (age < 24 * HOUR) return GROUPS[1];
  if (age < 7 * 24 * HOUR) return GROUPS[2];
  return GROUPS[3];
}

// Постер тайтла: мала копія твору, а картка знайденого з листа (`w-<id>`) має свій.
function posterOf(link: NoticeLink | null): string | null {
  if (link?.kind !== "title") return null;
  return link.id.startsWith("w-") ? `/board/waitlist/${link.id.slice(2)}/poster` : `/works/${link.id}/poster?size=small`;
}

// Центр сповіщень: бічна панель. Відкрив — усе прочитано, але нові в ній лишаються позначені, доки її не закрито.
export function NoticesWindow({ notices, onClose }: { notices: Notices; onClose: () => void }) {
  const navigate = useNavigate();
  const [fresh, setFresh] = useState<ReadonlySet<string>>(new Set());
  const [said, setSaid] = useState<Readonly<Record<string, string>>>({}); // відповідь сервера на дію: що вирішено чи чому ні
  const [busy, setBusy] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const { items, unread, loaded, failed, markRead, dismiss, refresh } = notices;

  // Нове запам'ятовуємо під час відображення: коли сервер скаже «прочитано», позначка лишається до закриття панелі.
  const unreadIds = items.filter((notice) => notice.unread).map((notice) => notice.id);
  if (unreadIds.some((id) => !fresh.has(id))) setFresh(new Set([...fresh, ...unreadIds]));

  useEffect(() => {
    if (unread > 0) markRead();
  }, [unread, markRead]);

  useEffect(() => {
    const timer = setInterval(() => { setNow(Date.now()); }, 30_000);
    return () => { clearInterval(timer); };
  }, []);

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

  // Прибрати: фокус одразу переходить на «Прибрати» сусіднього рядка (наступного, інакше попереднього), а коли рядків нема — на «Закрити».
  const remove = (event: MouseEvent<HTMLButtonElement>, notice: Notice) => {
    const panel = event.currentTarget.closest('[role="dialog"]');
    const buttons = [...(panel?.querySelectorAll<HTMLElement>("[data-dismiss]") ?? [])];
    const at = buttons.indexOf(event.currentTarget);
    (buttons[at + 1] ?? buttons[at - 1] ?? panel?.querySelector<HTMLElement>("[data-close]"))?.focus();
    dismiss(notice.id);
  };

  const groups = GROUPS.map((name) => ({ name, items: items.filter((notice) => groupOf(notice.at, now) === name) })).filter((group) => group.items.length > 0);

  return (
    <Window title="Сповіщення" side closeLabel="Закрити сповіщення" onClose={onClose}>
      {!loaded && failed && (
        <div role="alert" className="notice-state">
          <p>Не вдалося завантажити сповіщення. Перевір, що slate працює, і спробуй ще раз.</p>
          <Button onClick={refresh}>Повторити</Button>
        </div>
      )}
      {!loaded && !failed && <p role="status" className="notice-state text-muted">Завантаження…</p>}
      {loaded && failed && <p role="alert" className="notice-warning">Сервер не відповідає. Показано останній список.</p>}
      {loaded && items.length === 0 && (
        <div className="notice-state">
          <p role="status" className="text-lg">Сповіщень поки нема</p>
          <p className="text-muted">Тут з’являться оновлення роздач і результати пошуку.</p>
        </div>
      )}
      {groups.map((group) => (
        <Group key={group.name} name={group.name}>
          {group.items.map((notice) => (
            <Row
              key={notice.id}
              notice={notice}
              isNew={fresh.has(notice.id) || notice.unread}
              said={said[notice.id] ?? notice.resolved ?? null}
              busy={busy !== null}
              onOpen={() => { open(notice); }}
              onAct={(action) => { void act(notice, action); }}
              onRemove={(event) => { remove(event, notice); }}
            />
          ))}
        </Group>
      ))}
    </Window>
  );
}

function Group({ name, children }: { name: string; children: React.ReactNode }) {
  const id = useId();
  return (
    <div role="group" aria-labelledby={id} className="notice-group">
      <h3 id={id} className="caption">{name}</h3>
      <ul>{children}</ul>
    </div>
  );
}

function Row({ notice, isNew, said, busy, onOpen, onAct, onRemove }: {
  notice: Notice;
  isNew: boolean;
  said: string | null;
  busy: boolean;
  onOpen: () => void;
  onAct: (action: string) => void;
  onRemove: (event: MouseEvent<HTMLButtonElement>) => void;
}) {
  const body = <Body notice={notice} isNew={isNew} />;
  const actions = notice.actions ?? [];
  return (
    <li className="notice-row">
      <div className="notice-line">
        {notice.link === null ? (
          <div className="notice-main">{body}</div>
        ) : (
          <button type="button" className="notice-main notice-link" onClick={onOpen}>{body}</button>
        )}
        <Button variant="ghost" className="notice-dismiss" data-dismiss="" aria-label={`Прибрати сповіщення · ${notice.title}`} onClick={onRemove}>
          <Icon name="x" size={18} />
        </Button>
      </div>
      {actions.length > 0 && (
        <div className="notice-actions">
          {actions.map((item) => (
            <Button key={item.action} disabled={busy} onClick={() => { onAct(item.action); }}>{item.label}</Button>
          ))}
        </div>
      )}
      {said !== null && <p role="status" className="notice-said">{said}</p>}
    </li>
  );
}

function Art({ notice }: { notice: Notice }) {
  const poster = posterOf(notice.link);
  const [broken, setBroken] = useState(false);
  if (poster !== null && !broken) {
    return (
      <span data-art="poster" className="notice-art">
        <img src={poster} alt="" loading="lazy" onError={() => { setBroken(true); }} />
      </span>
    );
  }
  return (
    <span data-art="icon" className="notice-art">
      <Icon name={KIND_ICON[notice.kind]} />
    </span>
  );
}

function Body({ notice, isNew }: { notice: Notice; isNew: boolean }) {
  return (
    <>
      <Art notice={notice} />
      <span className="notice-copy">
        <span className="sr-only">{KIND_LABEL[notice.kind]}</span>
        <span className="notice-title">
          <span>{notice.title}</span>
          {isNew && <span role="img" aria-label="Нове" className="notice-dot" />}
        </span>
        {notice.text !== "" && <span className="notice-text">{notice.text}</span>}
        <time dateTime={notice.at}>{when(notice.at)}</time>
      </span>
    </>
  );
}
