import type { FieldProps } from "./Field";
/** The time zone as a choice, never typed (DL-180): every IANA zone the browser knows, shown with spaces
 * ("America/New York"). The starting zone is listed even when the browser's list leaves it out. */
export function TimezoneSelect({ value, onChange, ...field }: { value: string; onChange: (zone: string) => void } & FieldProps) {
  const zones = Intl.supportedValuesOf("timeZone");
  const options = zones.includes(value) ? zones : [value, ...zones];
  return (
    <select {...field} required value={value} onChange={(e) => onChange(e.target.value)}>
      {options.map((zone) => <option key={zone} value={zone}>{zone.replaceAll("_", " ")}</option>)}
    </select>
  );
}
