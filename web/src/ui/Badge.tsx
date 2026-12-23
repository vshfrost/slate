import type { ReactNode } from "react";

export type BadgeState = "available" | "downloading" | "watched" | "wishlist" | "found" | "waiting";

export function Badge(_props: { state: BadgeState; percent?: number }): ReactNode {
  throw new Error("not implemented");
}
