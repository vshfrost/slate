// Адреси E2E-стека з infra/compose.e2e.yaml: порти опубліковані лише на 127.0.0.1 у діапазоні 18000-18999.
export const API_URL = process.env["SLATE_E2E_API_URL"] ?? "http://127.0.0.1:18000";

// Заголовок сліду запиту; значення має відповідати app/infrastructure/http/correlation.py.
export const CORRELATION_HEADER = "x-correlation-id";
