import { useEffect, useState } from "react";
import { Link, Outlet, matchPath, useLocation, type RouteObject } from "react-router";

import { AccountPage } from "./account/AccountPage";
import type { Account as AccountData } from "./account/types";
import { Menu } from "./Menu";
import { useNotices } from "./notices/useNotices";
import { useEscapeBack } from "./place";
import { ProwlarrAccessProvider } from "./prowlarr/ProwlarrAccess";
import { QBittorrentAccessProvider } from "./qbittorrent/QBittorrentAccess";
import { SearchPage } from "./search/SearchPage";
import { SearchScreen } from "./search/SearchScreen";
import { Section } from "./Section";
import { TitlePage } from "./title/TitlePage";
import { AddPage } from "./torrent/AddPage";
import { Wall } from "./Wall";
import { WaitlistPage } from "./waitlist/WaitlistPage";

type Added = { title: string; how: "stream" | "download"; why: string | null };
const HOW = { stream: "стрім", download: "скачування" } as const;
const ADDED_MS = 8000; // стільки висить повідомлення про додане

// Після додавання з файлу .torrent: що додано, яким способом і чому.
function AddedNotice({ added }: { added: Added }) {
  const [shown, setShown] = useState(true);
  useEffect(() => {
    const timer = setTimeout(() => { setShown(false); }, ADDED_MS);
    return () => { clearTimeout(timer); };
  }, []);
  if (!shown) return null;
  const why = added.why === null ? "" : `. ${added.why}`;
  return (
    <p role="status" className="glass fixed bottom-6 left-1/2 z-20 w-[min(36rem,calc(100%-2rem))] -translate-x-1/2 rounded-card px-4 py-3">
      {`Додано: ${added.title} — ${HOW[added.how]}${why}`}
    </p>
  );
}

function Layout() {
  const location = useLocation();
  const { pathname } = location;
  const state = location.state as { added?: Added } | null;
  const added = state?.added;
  const onWall = pathname === "/";
  const onTitle = pathname.startsWith("/title/");
  const covered = onTitle || pathname === "/search"; // екран лежить поверх стіни, яка лишається під ним
  const notices = useNotices(matchPath("/search/:id", pathname)?.params.id ?? null);
  // Стіна лишається змонтованою під карткою й екраном пошуку: позиція прокрутки, підвантажене й фокус не губляться.
  // Екран відкрито напряму — стіну не вантажимо, доки людина на неї не повернеться.
  const [wallSeen, setWallSeen] = useState(onWall);
  if (onWall && !wallSeen) setWallSeen(true);
  if (!onWall && !covered && wallSeen) setWallSeen(false);
  return (
    // Доступ до Prowlarr і qBittorrent живе над розділами: сигнал не зупиняється, коли кабінет закрито.
    <ProwlarrAccessProvider>
      <QBittorrentAccessProvider>
        <Menu unread={notices.unread} notices={notices} />
        {/* Меню лежить поверх вмісту; екрани без перекриття (кабінет, лист очікування) мають відступ .page-top. */}
        <main className="min-h-screen">
          {onWall && added !== undefined && <AddedNotice added={added} />}
          {(onWall || (covered && wallSeen)) && (
            <div inert={covered} aria-hidden={covered || undefined}>
              <Wall shown={onWall} />
            </div>
          )}
          <Outlet />
        </main>
      </QBittorrentAccessProvider>
    </ProwlarrAccessProvider>
  );
}

// Esc у кабінеті — крок назад, і тоді, коли його дані ще вантажаться чи не завантажились.
function Account() {
  useEscapeBack();
  return <Section title="Кабінет" path="/board/account" render={(data) => <AccountPage account={data as AccountData} />} />;
}
const NotFound = () => (
  <section className="page-top px-8 pb-8">
    <h1 className="font-heading text-3xl">Сторінку не знайдено</h1>
    <Link to="/" className="btn mt-6">
      На борду
    </Link>
  </section>
);

// Адреси збігаються з тими, що сервер віддає як сторінку борди (app/infrastructure/http/board.py).
export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { path: "/", element: null },
      { path: "/title/:id", element: <TitlePage /> },
      { path: "/search", element: <SearchScreen /> },
      { path: "/search/:id", element: <SearchPage /> },
      { path: "/add", element: <AddPage /> },
      { path: "/wait", element: <WaitlistPage /> },
      { path: "/account", element: <Account /> },
      { path: "*", element: <NotFound /> },
    ],
  },
];
