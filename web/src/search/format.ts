// Числа в рядку роздачі: кома в дробах, «20 ГБ», «невідомо» замість порожнього.
const comma = (value: number) => String(Math.round(value * 10) / 10).replace(".", ",");

export const mbps = (value: number | null) => (value === null ? "невідомо" : `${comma(value)} Мбіт/с`);

export function gigabytes(bytes: number): string {
  if (bytes <= 0) return "? ГБ";
  return `${comma(bytes / 1024 ** 3)} ГБ`;
}
