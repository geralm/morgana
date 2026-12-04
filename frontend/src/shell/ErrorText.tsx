import type { ApiError } from "../types/api";
import { useI18n } from "../shared/i18n/I18n";

/** Shows an API error: the server's message when it has one (api.md §1), a generic one otherwise. */
export function ErrorText({ error }: { error: ApiError | string | null }) {
  const i18n = useI18n();
  if (error === null) {
    return null;
  }
  const text = typeof error === "string" ? error : error.message || i18n.t("error.generic");
  return (
    <p className="error" role="alert">
      {text}
    </p>
  );
}
