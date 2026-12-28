import type { ImgHTMLAttributes } from "react";

import noPoster from "../assets/no-poster.png";

// Напис «Без постера» уже на зображенні, окремого тексту не додаємо.
// Над стіною alt — назва тайтла: заглушка його заступає.
export function NoPoster({ className = "", alt = "Без постера", ...props }: Omit<ImgHTMLAttributes<HTMLImageElement>, "src">) {
  return <img src={noPoster} alt={alt} className={`aspect-[2/3] w-full object-cover ${className}`} {...props} />;
}
