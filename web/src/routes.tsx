import { Link, Outlet, useParams, type RouteObject } from "react-router";

import { Menu } from "./Menu";
import { Section } from "./Section";

function Layout() {
  return (
    <>
      <Menu />
      {/* Ширина стіни — без смуги меню; вікно від 1024 px (docs/web-board). */}
      <main className="mr-menu min-h-screen min-w-[calc(1024px-var(--spacing-menu))]">
        <Outlet />
      </main>
    </>
  );
}

const Wall = () => <Section title="Тайтли" path="/board/titles" />;
const Wait = () => <Section title="Лист очікування" path="/board/waitlist" />;
const Account = () => <Section title="Кабінет" path="/board/account" />;
function Title() {
  const { id = "" } = useParams();
  return <Section title="Тайтл" path={`/board/titles/${encodeURIComponent(id)}`} />;
}
function Search() {
  const { id = "" } = useParams();
  return <Section title="Пошук у мережі" path={`/board/searches/${encodeURIComponent(id)}`} />;
}
const NotFound = () => (
  <section className="px-8 py-8">
    <h1 className="font-heading text-3xl font-light">Сторінку не знайдено</h1>
    <Link to="/" className="mt-6 inline-grid min-h-11 place-items-center rounded-full border border-line px-6 font-medium">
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
      { path: "/search/:id", element: <Search /> },
      { path: "/wait", element: <Wait /> },
      { path: "/account", element: <Account /> },
      { path: "*", element: <NotFound /> },
    ],
  },
];
