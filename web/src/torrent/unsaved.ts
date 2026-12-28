import { useEffect } from "react";

// Відкрита форма налаштувань: файл, скинутий на сторінку, не має мовчки її закрити. `dirty` — є незбережені зміни.
let form: { dirty: boolean } | null = null;

export const openForm = () => form;

export function useUnsaved(dirty: boolean): void {
  useEffect(() => {
    form = { dirty };
    return () => { form = null; };
  }, [dirty]);
}
