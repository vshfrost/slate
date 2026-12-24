import { useState } from "react";
import { Link, Outlet, matchPath, useLocation, type RouteObject } from "react-router";

import { AccountPage } from "./account/AccountPage";
import type { Account as AccountData } from "./account/types";
import { Menu } from "./Menu";
import { useNotices } from "./notices/useNotices";
import { ProwlarrAccessProvider } from "./prowlarr/ProwlarrAccess";
import { QBittorrentAccessProvider } from "./qbittorrent/QBittorrentAccess";
import { NarrowProvider } from "./search/narrow";
import { SearchPage } from "./search/SearchPage";
import { Section } from "./Section";
import { TitlePage } from "./title/TitlePage";
import { Wall } from "./Wall";
import { WaitlistPage } from "./waitlist/WaitlistPage";

function Layout() {
  const { pathname } = useLocation();
  const onWall = pathname === "/";
  const onTitle = pathname.startsWith("/title/");
  const notices = useNotices(matchPath("/search/:id", pathname)?.params.id ?? null);
  // Стіна лишається змонтованою під карткою: позиція прокрутки, підвантажене й фокус не губляться.
  // Картку відкрито напряму — стіну не вантажимо, доки людина на неї не повернеться.
  const [wallSeen, setWallSeen] = useState(onWall);
  if (onWall && !wallSeen) setWallSeen(true);
  if (!onWall && !onTitle && wallSeen) setWallSeen(false);
  return (
    // Доступ до Prowlarr і qBittorrent живе над розділами: сигнал не зупиняється, коли кабінет закрито.
    <ProwlarrAccessProvider>
      <QBittorrentAccessProvider>
        <NarrowProvider>
          <Menu unread={notices.unread} notices={notices} />
          {/* Ширина стіни — без смуги меню; вікно від 1024 px (docs/web-board). */}
          <main className="mr-menu min-h-screen min-w-[calc(1024px-var(--spacing-menu))]">
            {(onWall || (onTitle && wallSeen)) && (
              <div inert={onTitle} aria-hidden={onTitle || undefined}>
                <Wall />
              </div>
            )}
            <Outlet />
          </main>
        </NarrowProvider>
      </QBittorrentAccessProvider>
    </ProwlarrAccessProvider>
  );
}

const Account = () => (
  <Section title="Кабінет" path="/board/account" render={(data) => <AccountPage account={data as AccountData} />} />
);
const NotFound = () => (
  <section className="px-8 py-8">
    <h1 className="font-heading text-3xl font-light">Сторінку не знайдено</h1>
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
      { path: "/search/:id", element: <SearchPage /> },
      { path: "/wait", element: <WaitlistPage /> },
      { path: "/account", element: <Account /> },
      { path: "*", element: <NotFound /> },
    ],
  },
];
