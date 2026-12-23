import { useId, type InputHTMLAttributes } from "react";

// Підпис завжди видно й пов'язано з полем; помилка читається з полем і оголошується.
export function Field({ label, error, id, className = "", ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string }) {
  const auto = useId();
  const inputId = id ?? auto;
  const errorId = `${inputId}-error`;
  return (
    <div className="grid gap-2">
      <label htmlFor={inputId} className="text-muted">{label}</label>
      <input id={inputId} className={`field ${className}`} aria-invalid={error === undefined ? undefined : true}
        aria-describedby={error === undefined ? undefined : errorId} {...props} />
      {error !== undefined && <p id={errorId} role="alert" className="text-danger">{error}</p>}
    </div>
  );
}
