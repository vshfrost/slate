import type { InputHTMLAttributes } from "react";

// Перемикач «увімкнено/вимкнено»: скляний повзунок на справжньому прапорці з роллю switch, підпис — його назва.
export function Switch({ label, className = "", ...props }: Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "role"> & { label: string }) {
  return (
    <label className={`switch-label ${className}`}>
      <span>{label}</span>
      <input type="checkbox" role="switch" className="switch" {...props} />
    </label>
  );
}
