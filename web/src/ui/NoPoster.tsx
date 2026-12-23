import noPoster from "../assets/no-poster.png";

// Напис «Без постера» уже на зображенні, окремого тексту не додаємо.
export function NoPoster({ className = "" }: { className?: string }) {
  return <img src={noPoster} alt="Без постера" className={`aspect-[2/3] w-full object-cover ${className}`} />;
}
