import type { ModelOption } from "../types/api";

/** DL-184: the model the form shows once the provider lists its models: the one already chosen, else the one Morgana
 * suggests for this provider, else none (the owner chooses). */
export class ModelSuggestion {
  pick(models: ModelOption[], chosen: string): string {
    return chosen || models.find((m) => m.recommended)?.id || "";
  }
}
