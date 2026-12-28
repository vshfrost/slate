import type { InputHTMLAttributes } from "react";

// Перемикач «увімкнено/вимкнено»: справжній прапорець з роллю switch, підпис — його назва.
export function Switch({ label, className = "", ...props }: Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "role"> & { label: string }) {
  return (
    <label className={`flex min-h-[44px] items-center justify-between gap-4 ${className}`}>
      <span>{label}</span>
      <input type="checkbox" role="switch" className="size-6 shrink-0 accent-accent" {...props} />
    </label>
  );
}
