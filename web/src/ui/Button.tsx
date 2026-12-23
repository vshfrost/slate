import type { ButtonHTMLAttributes } from "react";

const VARIANT = { primary: "btn-primary", secondary: "", ghost: "btn-ghost", danger: "btn-danger" } as const;

export function Button({ variant = "secondary", className = "", type = "button", ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof VARIANT }) {
  return <button type={type} className={`btn ${VARIANT[variant]} ${className}`} {...props} />;
}
