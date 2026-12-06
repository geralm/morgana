/** DL-150: a tag's color is its slot (0-7) from the server's TagPalette (tags in creation order), shown with the
 * validated 8-hue categorical palette in styles.css (`--tag-0` … `--tag-7`, light and dark steps). */
export class TagColors {
  static readonly COUNT = 8;

  variable(slot: number | null | undefined): string {
    return `var(--tag-${Math.abs(slot ?? 0) % TagColors.COUNT})`;
  }
}
