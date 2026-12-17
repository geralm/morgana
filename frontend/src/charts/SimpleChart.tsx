import { useId, useMemo, type ReactNode } from "react";
import { MoneyFormatter } from "../shared/MoneyFormatter";
import { useI18n } from "../shared/i18n/I18n";
import type { MessageKey } from "../shared/i18n/en";
import type { ChartAttachment } from "../types/api";

/** Bar and line charts without a library (DL-82, FR-ANA-8). It draws the engine's values as they arrive and
 * computes no figure: bar lengths and line heights are only scaled to the largest value. Bars run
 * horizontally so long product names fit at 360 px; the figures are also in a table for screen readers. `notes`
 * (DL-151) are optional marks shown under a bar's name, such as a product's hint and tags. */
export function SimpleChart({ chart, notes }: { chart: ChartAttachment; notes?: ReactNode[] }) {
  const i18n = useI18n();
  const money = useMemo(() => new MoneyFormatter(i18n.language), [i18n]);
  const show = (value: number) =>
    chart.unit === "money" && chart.currency ? money.fromMinor(value, chart.currency) : String(value);
  const labels = chart.labels.map((label) => label ?? i18n.t("chart.unclassified"));
  const basisKey = `chart.basis.${chart.basis}` as MessageKey;
  return (
    <figure className="chart" aria-label={chart.title}>
      <figcaption>{chart.title}</figcaption>
      {chart.kind === "bar" ? <Bars labels={labels} values={chart.values} show={show} notes={notes} />
        : <Line labels={labels} values={chart.values} show={show} />}
      <table className="sr-only">
        <caption>{i18n.t("chart.data")}</caption>
        <tbody>
          {chart.values.map((value, i) => <tr key={i}><th scope="row">{labels[i]} {notes?.[i]}</th><td>{show(value)}</td></tr>)}
        </tbody>
      </table>
      <p className="chart-notes muted">
        {chart.unit === "money" && <span>{i18n.t(basisKey)}. </span>}
        {chart.pending > 0 && <span>{i18n.t("chart.pending", { count: chart.pending })} </span>}
        {chart.missing > 0 && <span>{i18n.t("chart.missing", { count: chart.missing })}</span>}
      </p>
    </figure>
  );
}

function Bars({ labels, values, show, notes }: { labels: string[]; values: number[]; show: (v: number) => string;
                notes?: ReactNode[] }) {
  const top = Math.max(...values.map(Math.abs), 1);
  return (
    <ul className="chart-bars" aria-hidden="true">
      {values.map((value, i) => (
        <li key={i} title={`${labels[i]}: ${show(value)}`}>
          <span className="chart-label">{labels[i]}{notes?.[i]}</span>
          <span className="chart-track">
            <span className="chart-bar" style={{ width: `${(Math.abs(value) / top) * 100}%` }} />
          </span>
          <span className="chart-value">{show(value)}</span>
        </li>
      ))}
    </ul>
  );
}

function Line({ labels, values, show }: { labels: string[]; values: number[]; show: (v: number) => string }) {
  const width = 300, height = 120, pad = 8;
  const low = Math.min(...values), high = Math.max(...values);
  const span = high - low || 1;
  const x = (i: number) => values.length === 1 ? width / 2 : pad + (i * (width - 2 * pad)) / (values.length - 1);
  const y = (v: number) => height - pad - ((v - low) / span) * (height - 2 * pad);
  const points = values.map((v, i) => `${x(i)},${y(v)}`).join(" ");
  const fill = useId();   // DL-172: the area under the line fades from the chart colour to clear
  const area = values.length > 1 ? `${x(0)},${height} ${points} ${x(values.length - 1)},${height}` : "";
  return (
    <div className="chart-line" aria-hidden="true">
      <div className="chart-axis">
        <span>{show(high)}</span>
        <span>{show(low)}</span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" role="presentation">
        <defs>
          <linearGradient id={fill} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" className="chart-fill-top" />
            <stop offset="1" className="chart-fill-bottom" />
          </linearGradient>
        </defs>
        {area && <polygon points={area} fill={`url(#${fill})`} />}
        <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke" />
        {values.map((v, i) => <circle key={i} cx={x(i)} cy={y(v)} r="3" fill="currentColor" />)}
      </svg>
      <div className="chart-x">
        <span>{labels[0]}</span>
        {labels.length > 1 && <span>{labels[labels.length - 1]}</span>}
      </div>
    </div>
  );
}
