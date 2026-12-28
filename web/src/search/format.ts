// Числа в рядку роздачі: кома в дробах, «20 ГБ», «невідомо» замість порожнього.
const comma = (value: number) => String(Math.round(value * 10) / 10).replace(".", ",");

export const mbps = (value: number | null) => (value === null ? "невідомо" : `${comma(value)} Мбіт/с`);

// Обсяг у ГБ; нуль теж число (залишок місця може бути нульовим).
export const amount = (bytes: number) => `${comma(bytes / 1024 ** 3)} ГБ`;

// Розмір роздачі: невідомий (не більше нуля) — «? ГБ».
export const gigabytes = (bytes: number) => (bytes <= 0 ? "? ГБ" : amount(bytes));
