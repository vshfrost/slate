import { useId, type InputHTMLAttributes, type ReactNode } from "react";

// Рядки налаштувань за макетом: назва ліворуч із поясненням під нею, керування праворуч, знизу лінія.

// Перемикач у рядку: назва — ім'я перемикача, пояснення — його опис. Натискання на рядок теж перемикає.
export function Toggle({ label, about, ...props }: Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "role"> & { label: string; about?: string }) {
  const id = useId();
  return (
    <label className="st-toggle">
      <span className="st-text">
        <span id={`${id}-title`} className="st-title">{label}</span>
        {about !== undefined && <span id={`${id}-about`} className="st-about">{about}</span>}
      </span>
      <input type="checkbox" role="switch" className="switch" aria-labelledby={`${id}-title`} aria-describedby={about === undefined ? undefined : `${id}-about`} {...props} />
    </label>
  );
}

// Рядок із лінією знизу; `children` — те, що праворуч.
export function Line({ title, about, htmlFor, error, children }: { title: string; about?: string; htmlFor: string; error?: string | undefined; children: ReactNode }) {
  return (
    <div className="st-line">
      <div className="st-toggle">
        <div className="st-text">
          <label htmlFor={htmlFor} className="st-title">{title}</label>
          {about !== undefined && <p className="st-about">{about}</p>}
        </div>
        {children}
      </div>
      {error !== undefined && <p id={`${htmlFor}-error`} role="alert" className="mt-2 text-danger">{error}</p>}
    </div>
  );
}
