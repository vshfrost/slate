import type { ButtonHTMLAttributes, Ref } from "react";

const VARIANT = { primary: "btn-primary", secondary: "", ghost: "btn-ghost", danger: "btn-danger" } as const;

export function Button({ variant = "secondary", className = "", type = "button", ref, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof VARIANT; ref?: Ref<HTMLButtonElement> }) {
  return <button ref={ref} type={type} className={`btn ${VARIANT[variant]} ${className}`} {...props} />;
}
