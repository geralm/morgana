/** Each reason the backend sends for a failed AI provider call (ProviderGate.reason, DL-176) and how many fixes its
 * help lists (texts `providerHelp.<reason>.cause` and `.fix1`…). A reason not here shows the `unknown` help. */
export const PROVIDER_HELP = {
  key_refused: 3, no_credit: 2, rate_limited: 1, no_connection: 2, timeout: 2, provider_down: 2,
  model_not_found: 1, request_refused: 2, unknown: 3,
} as const;
export type ProviderReason = keyof typeof PROVIDER_HELP;
