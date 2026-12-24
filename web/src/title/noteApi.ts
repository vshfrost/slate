import type { Note } from "./types";

const JSON_HEADERS = { Accept: "application/json", "Content-Type": "application/json" };
const pathOf = (id: string) => `/board/titles/${id}/note`;

export type Saved =
  | { kind: "saved"; note: Note }
  | { kind: "changed" } // 409: нотатку вже змінили
  | { kind: "failed" };

export async function saveNote(id: string, text: string, revision: number): Promise<Saved> {
  try {
    const response = await fetch(pathOf(id), { method: "PUT", headers: JSON_HEADERS, body: JSON.stringify({ text, revision }) });
    if (response.ok) return { kind: "saved", note: (await response.json()) as Note };
    if (response.status === 409) return { kind: "changed" };
  } catch {
    // мережа чи хибне тіло — те саме, що збій сервера
  }
  return { kind: "failed" };
}

export async function loadNote(id: string): Promise<Note | null> {
  try {
    const response = await fetch(pathOf(id), { headers: { Accept: "application/json" } });
    return response.ok ? ((await response.json()) as Note) : null;
  } catch {
    return null;
  }
}
