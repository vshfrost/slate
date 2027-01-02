// Розклад перевірок: чиста логіка без відображення.

// Чи є в списку два часи ближче ніж за 15 хвилин (зокрема через північ).
export function tooClose(times: string[]): boolean {
  throw new Error(`not implemented: ${times.join()}`);
}

// «Наступна перевірка 29.03 о 09:00» з часу відповіді сервера.
export function nextLabel(iso: string): string {
  throw new Error(`not implemented: ${iso}`);
}
