import { useEffect, useState } from "react";
import { useLocation } from "react-router";

import { loadSection } from "../api";
import { useKeepPlace, useSavedPlace } from "../place";
import { Overview } from "./Overview";
import type { Section } from "./draft";
import { Gear, SettingsView } from "./SettingsView";
import type { Account } from "./types";

// Що памʼятає кабінет, коли з нього йдуть: огляд чи налаштування, їхній розділ і прокрутку.
type Place = { settings: boolean; section: Section; scroll: number };

// Кабінет: огляд і налаштування (шестерня їх перемикає). Збій сервісу не закриває кабінет: він у блоці свого сервісу.
export function AccountPage({ account: first }: { account: Account }) {
  const [account, setAccount] = useState(first);
  // Лист очікування відкриває кабінет одразу на розділі налаштувань («Розклад»).
  const fromState = (useLocation().state as { settings?: Section } | null)?.settings;
  const place = useSavedPlace("cabinet") as Place | undefined;
  const [settings, setSettings] = useState(place?.settings ?? fromState !== undefined);
  // З огляду відкривається свій розділ (місце → «Завантаження», час → «Розклад»); шестерня — налаштування з початку.
  const [section, setSection] = useState<Section>(place?.section ?? fromState ?? "Пошук");
  // Повернення в налаштування: прокручувати нема куди, доки їх не намальовано.
  const [drawn, setDrawn] = useState(place?.settings !== true);
  useKeepPlace<Place>(
    "cabinet",
    drawn,
    () => ({ settings, section, scroll: window.scrollY }),
    (saved) => { window.scrollTo(0, saved.scroll); },
  );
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
    const close = () => {
      setSettings(false);
      setDrawn(true);
    };
    return <SettingsView account={account} section={section} onSection={setSection} onDrawn={setDrawn} close={close} saved={() => { setStale(true); }} />;
  }
  return (
    <>
      <Gear settings={false} onClick={() => { setSection("Пошук"); setSettings(true); }} />
      <Overview account={account} open={(chosen) => { setSection(chosen); setSettings(true); }} />
    </>
  );
}
