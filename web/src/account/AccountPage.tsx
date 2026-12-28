import { useEffect, useState } from "react";
import { useLocation } from "react-router";

import { loadSection } from "../api";
import { Overview } from "./Overview";
import type { Section } from "./draft";
import { Gear, SettingsView } from "./SettingsView";
import type { Account } from "./types";

// Кабінет: огляд і налаштування (шестерня їх перемикає). Збій сервісу не закриває кабінет: він у блоці свого сервісу.
export function AccountPage({ account: first }: { account: Account }) {
  const [account, setAccount] = useState(first);
  // Лист очікування відкриває кабінет одразу на розділі налаштувань («Розклад»).
  const fromState = (useLocation().state as { settings?: Section } | null)?.settings;
  const [settings, setSettings] = useState(fromState !== undefined);
  // Розділ, який відкрито з огляду (місце → «Завантаження», час → «Розклад»); шестерня відкриває налаштування з початку.
  const [opened, setOpened] = useState(fromState);
  // Після збереження огляд (ліміт, наступні перевірки) перечитується: його числа залежать від налаштувань.
  const [stale, setStale] = useState(false);

  useEffect(() => {
    if (settings || !stale) return;
    const controller = new AbortController();
    loadSection("/board/account", controller.signal).then(
      (loaded) => {
        if (loaded.kind === "ready") setAccount(loaded.data as Account);
        setStale(false);
      },
      () => undefined,
    );
    return () => { controller.abort(); };
  }, [settings, stale]);

  if (settings) {
    return <SettingsView account={account} section={opened} close={() => { setSettings(false); }} saved={() => { setStale(true); }} />;
  }
  return (
    <>
      <Gear settings={false} onClick={() => { setOpened(undefined); setSettings(true); }} />
      <Overview account={account} open={(section) => { setOpened(section); setSettings(true); }} />
    </>
  );
}
