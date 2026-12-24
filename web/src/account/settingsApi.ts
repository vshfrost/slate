import type { Settings, SettingsData } from "./types";

const PATH = "/board/settings";
const JSON_HEADERS = { Accept: "application/json", "Content-Type": "application/json" };

export type SaveBody = Omit<Settings, "disabled_trackers"> & { revision: string; disabled_trackers?: string[] };
export type FieldError = { field: string; message: string };
export type Saved =
  | { kind: "saved"; data: SettingsData }
  | { kind: "refused"; errors: FieldError[] } // 422: відмова біля полів
  | { kind: "changed" } // 409: налаштування вже змінили
  | { kind: "failed" };

export async function loadSettings(): Promise<SettingsData> {
  const response = await fetch(PATH, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`API відповів ${String(response.status)}`);
  return (await response.json()) as SettingsData;
}

export async function saveSettings(body: SaveBody): Promise<Saved> {
  try {
    const response = await fetch(PATH, { method: "PUT", headers: JSON_HEADERS, body: JSON.stringify(body) });
    if (response.ok) return { kind: "saved", data: (await response.json()) as SettingsData };
    if (response.status === 409) return { kind: "changed" };
    if (response.status === 422) {
      const refusal = (await response.json()) as { field_errors?: FieldError[] };
      return { kind: "refused", errors: refusal.field_errors ?? [] };
    }
  } catch {
    // мережа чи хибне тіло — те саме, що збій сервера
  }
  return { kind: "failed" };
}
