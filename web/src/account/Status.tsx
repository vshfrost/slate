import { useLayoutEffect } from "react";
import { useNavigate } from "react-router";

import { addressOf, type Section } from "./draft";
import { Overview } from "./Overview";
import type { Account } from "./types";

// «Стан системи»: огляд на весь екран. Місце й час відкривають свій розділ на місці «Стану системи» (без нового кроку «Назад»).
export function Status({ account, onDrawn }: { account: Account; onDrawn: () => void }) {
  const navigate = useNavigate();
  useLayoutEffect(() => { onDrawn(); }, [onDrawn]);
  return <Overview account={account} open={(section: Section) => { void navigate(addressOf(section), { replace: true }); }} />;
}
