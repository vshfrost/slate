const GB = 1024 ** 3;

// Цілі гігабайти (1 ГБ = 1024³ байтів), округлені вниз: показуємо лише те, що точно є. Нижче нуля не буває.
export function wholeGb(bytes: number): number {
  return Math.max(0, Math.floor(bytes / GB));
}
