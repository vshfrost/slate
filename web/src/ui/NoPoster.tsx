import type { ImgHTMLAttributes } from "react";

import noPoster from "../assets/no-poster.png";

// Напис «Без постера» уже на зображенні, окремого тексту не додаємо.
export function NoPoster({ className = "", ...props }: Omit<ImgHTMLAttributes<HTMLImageElement>, "src" | "alt">) {
  return <img src={noPoster} alt="Без постера" className={`aspect-[2/3] w-full object-cover ${className}`} {...props} />;
}
