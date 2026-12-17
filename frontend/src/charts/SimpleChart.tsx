import { useEffect, useId, useMemo, useRef, useState, type PointerEvent, type ReactNode } from "react";
import { MoneyFormatter } from "../shared/MoneyFormatter";
import { useI18n } from "../shared/i18n/I18n";
import type { MessageKey } from "../shared/i18n/en";
import type { ChartAttachment } from "../types/api";

/** Bar and line charts without a library (DL-82, FR-ANA-8). It draws the engine's values as they arrive and
 * computes no figure: bar lengths and line heights are only scaled to the largest value. DL-174: the line is a
 * smooth glowing curve over a gradient area with a hover tooltip, and both kinds draw in once (not with reduced
 * motion). Bars run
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
            <span className="chart-bar" style={{ width: `${(Math.abs(value) / top) * 100}%`, animationDelay: `${i * 60}ms` }} />
          </span>
          <span className="chart-value">{show(value)}</span>
        </li>
      ))}
    </ul>
  );
}

const HEIGHT = 200;
const PAD = { top: 16, bottom: 8, side: 12 };

/** A smooth path through evenly spaced points that never overshoots them (monotone cubic Hermite), so the curve
 * never shows a dip or a peak the data does not have. */
class MonotoneCurve {
  static path(points: [number, number][]): string {
    if (points.length < 2) return "";
    const n = points.length;
    const slopes = points.slice(1).map(([x, y], i) => (y - points[i]![1]) / (x - points[i]![0]));
    const tangents = points.map((_, i) => {
      if (i === 0) return slopes[0]!;
      if (i === n - 1) return slopes[n - 2]!;
      const [a, b] = [slopes[i - 1]!, slopes[i]!];
      return a * b <= 0 ? 0 : (2 * a * b) / (a + b);   // the harmonic mean: flat at a turn, never past a point
    });
    let d = `M${points[0]![0]},${points[0]![1]}`;
    for (let i = 0; i < n - 1; i++) {
      const [[x0, y0], [x1, y1]] = [points[i]!, points[i + 1]!];
      const third = (x1 - x0) / 3;
      d += ` C${x0 + third},${y0 + tangents[i]! * third} ${x1 - third},${y1 - tangents[i + 1]! * third} ${x1},${y1}`;
    }
    return d;
  }
}

function Line({ labels, values, show }: { labels: string[]; values: number[]; show: (v: number) => string }) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [hover, setHover] = useState<number | null>(null);
  const ids = useId();
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // The area needs a zero baseline to be honest; the axis runs from 0 (or the lowest value, if below 0) to the top.
  const low = Math.min(0, ...values), high = Math.max(...values, 0);
  const span = high - low || 1;
  const x = (i: number) => values.length === 1 ? width / 2 : PAD.side + (i * (width - 2 * PAD.side)) / (values.length - 1);
  const y = (v: number) => PAD.top + (1 - (v - low) / span) * (HEIGHT - PAD.top - PAD.bottom);
  const points = values.map((v, i) => [x(i), y(v)] as [number, number]);
  const line = MonotoneCurve.path(points);
  const base = y(Math.max(low, 0));
  const area = line && `${line} L${x(values.length - 1)},${base} L${x(0)},${base} Z`;
  const crowded = values.length > 2 && (width - 2 * PAD.side) / (values.length - 1) < 64;

  function pick(event: PointerEvent<SVGSVGElement>) {
    const left = event.currentTarget.getBoundingClientRect().left;
    const at = event.clientX - left;
    let nearest = 0;
    points.forEach(([px], i) => { if (Math.abs(px - at) < Math.abs(points[nearest]![0] - at)) nearest = i; });
    setHover(nearest);
  }

  return (
    <div className="chart-line" aria-hidden="true">
      <div className="chart-axis">
        <span>{show(high)}</span>
        <span>{show(low)}</span>
      </div>
      <div className="chart-plot" ref={box}>
        {width > 0 && (
          <svg width={width} height={HEIGHT} onPointerMove={pick} onPointerDown={pick} onPointerLeave={() => setHover(null)}>
            <defs>
              <linearGradient id={`${ids}-fill`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" className="chart-fill-top" />
                <stop offset="1" className="chart-fill-bottom" />
              </linearGradient>
              <filter id={`${ids}-glow`} x="-10%" y="-30%" width="120%" height="160%">
                <feGaussianBlur stdDeviation="5" />
              </filter>
            </defs>
            {[0, 0.5, 1].map((f) => {
              const gy = PAD.top + f * (HEIGHT - PAD.top - PAD.bottom);
              return <line key={f} className="chart-grid" x1={0} x2={width} y1={gy} y2={gy} />;
            })}
            {area && <path className="chart-area" d={area} fill={`url(#${ids}-fill)`} />}
            {line && <path className="chart-glow" d={line} pathLength={1} filter={`url(#${ids}-glow)`} />}
            {line && <path className="chart-stroke" d={line} pathLength={1} />}
            {hover !== null && <line className="chart-cross" x1={points[hover]![0]} x2={points[hover]![0]} y1={PAD.top} y2={HEIGHT} />}
            {points.map(([px, py], i) => (
              <circle key={i} className={`chart-dot ${hover === i ? "active" : ""}`} cx={px} cy={py} r={hover === i ? 6 : 3.5} />
            ))}
          </svg>
        )}
        {hover !== null && width > 0 && (
          <div className="chart-tip" style={{ left: Math.min(Math.max(points[hover]![0], 60), width - 60), top: points[hover]![1] }}>
            <small>{labels[hover]}</small>
            <strong>{show(values[hover]!)}</strong>
          </div>
        )}
      </div>
      <div className="chart-x">
        {labels.map((label, i) => (
          // where months are closer than a label's width, every other one is named (the last always is)
          crowded && i % 2 !== (labels.length - 1) % 2 ? null
            : <span key={i} style={{ left: width ? x(i) : undefined }}>{label}</span>
        ))}
      </div>
    </div>
  );
}
