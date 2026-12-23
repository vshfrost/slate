import { Link, Outlet, useParams, type RouteObject } from "react-router";

import { AccountPage } from "./account/AccountPage";
import type { Account as AccountData } from "./account/types";
import { Menu } from "./Menu";
import { ProwlarrAccessProvider } from "./prowlarr/ProwlarrAccess";
import { QBittorrentAccessProvider } from "./qbittorrent/QBittorrentAccess";
import { SearchPage } from "./search/SearchPage";
import { Section } from "./Section";
import { Wall } from "./Wall";

function Layout() {
  return (
    // Доступ до Prowlarr і qBittorrent живе над розділами: сигнал не зупиняється, коли кабінет закрито.
    <ProwlarrAccessProvider>
      <QBittorrentAccessProvider>
        <Menu />
        {/* Ширина стіни — без смуги меню; вікно від 1024 px (docs/web-board). */}
        <main className="mr-menu min-h-screen min-w-[calc(1024px-var(--spacing-menu))]">
          <Outlet />
        </main>
      </QBittorrentAccessProvider>
    </ProwlarrAccessProvider>
  );
}

const Wait = () => <Section title="Лист очікування" path="/board/waitlist" />;
const Account = () => (
  <Section title="Кабінет" path="/board/account" render={(data) => <AccountPage account={data as AccountData} />} />
);
function Title() {
  const { id = "" } = useParams();
  return <Section title="Тайтл" path={`/board/titles/${encodeURIComponent(id)}`} />;
}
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
      { path: "/", element: <Wall /> },
      { path: "/title/:id", element: <Title /> },
      { path: "/search/:id", element: <SearchPage /> },
      { path: "/wait", element: <Wait /> },
      { path: "/account", element: <Account /> },
      { path: "*", element: <NotFound /> },
    ],
  },
];
