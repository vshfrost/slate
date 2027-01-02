import { useCallback, useState } from "react";
import { Navigate, useLocation } from "react-router";

import { useKeepPlace, useEscapeBack } from "../place";
import { Section as Screen } from "../Section";
import { ACCOUNTS, addressOf, isPage, STATUS, type Page } from "./draft";
import { AccountsView, SettingsView } from "./SettingsView";
import { Status } from "./Status";
import type { Account } from "./types";

// Що памʼятає екран налаштувань, коли з нього йдуть: прокрутку. Розділ — у адресі.
type Place = { scroll: number };

function Shell({ account, page }: { account: Account; page: Page }) {
  // Налаштування читаються, коли вперше відкрито розділ, а не «Стан системи»; далі чернетка живе, доки відкрито екран.
  const needed = page !== STATUS && page !== ACCOUNTS;
  const [wanted, setWanted] = useState(needed);
  if (needed && !wanted) setWanted(true);
  // Повернення на екран: прокручувати нема куди, доки вміст не намальовано.
  const [drawn, setDrawn] = useState(false);
  const draw = useCallback(() => { setDrawn(true); }, []);
  useKeepPlace<Place>(
    "settings",
    drawn,
    () => ({ scroll: window.scrollY }),
    (saved) => { window.scrollTo(0, saved.scroll); },
  );
  if (!wanted) return page === ACCOUNTS ? <AccountsView onDrawn={draw} /> : <Status account={account} onDrawn={draw} />;
  return <SettingsView account={account} page={page} onDrawn={draw} />;
}

// Налаштування: шість розділів і «Стан системи», кожен зі своєю адресою `/settings/<розділ>`. Розділи змінюються без нового кроку
// історії, а чернетка одна на всі. Збій сервісу не закриває екран: він у блоці свого сервісу.
export function SettingsPage() {
  const name = useLocation().pathname.split("/")[2];
  useEscapeBack();
  if (!isPage(name)) return <Navigate to={addressOf("languages")} replace />;
  return <Screen title="Кабінет" path="/board/account" render={(data) => <Shell account={data as Account} page={name} />} />;
}
