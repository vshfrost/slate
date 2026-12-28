import type { ButtonHTMLAttributes, Ref } from "react";

// Усі варіанти — скляна клавіша `.btn`; головна дія й небезпека лише міняють колір (styles.css).
const VARIANT = { primary: "btn-primary", secondary: "", ghost: "", danger: "btn-danger" } as const;

export function Button({ variant = "secondary", className = "", type = "button", ref, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof VARIANT; ref?: Ref<HTMLButtonElement> }) {
  return <button ref={ref} type={type} className={`btn ${VARIANT[variant]} ${className}`} {...props} />;
}
