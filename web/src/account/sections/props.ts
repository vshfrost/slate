import type { Draft, Errors } from "../draft";
import type { SettingsData } from "../types";

// Що кожен розділ налаштувань отримує: чернетку, пояснення біля полів і спосіб її змінити.
export type SectionProps = {
  draft: Draft;
  errors: Errors;
  change: (patch: Partial<Draft>) => void;
  data: SettingsData;
};
