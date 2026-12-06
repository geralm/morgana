import type { ApiError } from "../types/api";
import type { MessageKey } from "./i18n/en";
import type { I18n } from "./i18n/I18n";

/** DL-157: a refused backup explained in the owner's language; other errors keep the server's message. */
export class BackupErrors {
  private static readonly CODES = new Set([
    "not_a_backup", "backup_newer", "backup_incomplete", "backup_damaged", "backup_too_large",
    "backup_file_unreadable", "backup_file_changed", "restore_expired", "restore_failed",
  ]);

  explain(error: ApiError | null, i18n: I18n): ApiError | null {
    if (error === null || !BackupErrors.CODES.has(error.code)) return error;
    return { ...error, message: i18n.t(`backup.error.${error.code}` as MessageKey) };
  }
}
