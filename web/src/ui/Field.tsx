import type { InputHTMLAttributes, ReactNode } from "react";

export function Field(_props: InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string }): ReactNode {
  throw new Error("not implemented");
}
