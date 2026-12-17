import mark from "../theme/logos/morgana-mark.svg";

/** The wordmark's own proportions (its viewBox, 1577 × 330), so it is never stretched or squeezed. */
const RATIO = 1577 / 330;

/** The Morgana logo (DL-174) in any colour and size. Only the height is set; the width follows the logo's
 * proportions. The SVG is a mask, so the colour is a theme token, never a colour baked into the file. */
export function BrandLogo({ height = 28, color = "var(--logo)" }: { height?: number; color?: string }) {
  const shape = `url("${mark}") center / contain no-repeat`;
  return (
    <span className="brand-logo" role="img" aria-label="Morgana"
      style={{ height, width: height * RATIO, backgroundColor: color, mask: shape, WebkitMask: shape }} />
  );
}
