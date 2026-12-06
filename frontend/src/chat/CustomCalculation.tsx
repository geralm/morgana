import { useI18n } from "../shared/i18n/I18n";
import type { CustomCalculationAttachment } from "../types/api";

/** FR-ANA-3, DL-132: a custom calculation under the reply, labeled from what the `run_python` tool stored (not
 * from the assistant's wording): the label, the method, the assumptions, the rows left out for unread values,
 * and the code, collapsed until asked for. The code is shown as text only; nothing here runs it. */
export function CustomCalculation({ calc }: { calc: CustomCalculationAttachment }) {
  const i18n = useI18n();
  const leftOut = Object.values(calc.left_out_pending).reduce((a, b) => a + b, 0);
  return (
    <section className="custom-calc" aria-label={i18n.t("calc.label")}>
      <p className="custom-calc-label">{i18n.t("calc.label")}</p>
      <p><span className="muted">{i18n.t("calc.method")}</span> {calc.method}</p>
      {calc.assumptions.length > 0 && (
        <>
          <p className="muted">{i18n.t("calc.assumptions")}</p>
          <ul>{calc.assumptions.map((a, i) => <li key={i}>{a}</li>)}</ul>
        </>
      )}
      {leftOut > 0 && <p className="muted">{i18n.t("calc.left_out", { count: leftOut })}</p>}
      <details className="custom-calc-code">
        <summary>{i18n.t("calc.show_code")}</summary>
        <pre><code>{calc.code}</code></pre>
      </details>
    </section>
  );
}
