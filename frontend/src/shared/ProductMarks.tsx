import { useMemo } from "react";
import { useI18n } from "./i18n/I18n";
import { TagColors } from "./TagColors";

/** DL-150: small marks next to a product: a bulb when a hint was learned for it (with its category on hover and
 * for screen readers), and each tag as a colored dot with its name (identity never by color alone). Nothing is
 * shown when there is neither. */
export interface TagMark {
  name: string;
  slot: number;
}

export function ProductMarks({ hint, tags, compact = false }: {
  hint: string | null | undefined; tags: TagMark[] | undefined; compact?: boolean;
}) {
  const i18n = useI18n();
  const colors = useMemo(() => new TagColors(), []);
  if (!hint && !(tags && tags.length)) return null;
  return (
    <span className={compact ? "product-marks compact" : "product-marks"}>
      {hint && (
        <span className="hint-mark" role="img" title={i18n.t("marks.hint", { category: hint })}
          aria-label={i18n.t("marks.hint", { category: hint })}>
          <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor"
            strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M9 18h6M10 21h4M12 3a6 6 0 00-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0012 3z" />
          </svg>
        </span>
      )}
      {tags?.map((tag) => (
        // DL-155: compact (one-line tables) shows the dot alone; its name is its title and its accessible name
        <span key={tag.name} className="tag-chip" title={i18n.t("marks.tag", { tag: tag.name })}
          role={compact ? "img" : undefined} aria-label={compact ? i18n.t("marks.tag", { tag: tag.name }) : undefined}>
          <span className="tag-dot" style={{ background: colors.variable(tag.slot) }} aria-hidden="true" />
          {!compact && tag.name}
        </span>
      ))}
    </span>
  );
}
