import type { ReactNode } from "react";

export function EmptyState({ children }: { children: ReactNode }) {
  return <p role="status" className="py-8 text-center text-muted">{children}</p>;
}
