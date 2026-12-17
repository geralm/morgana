import type { FieldProps } from "./Field";
import { useEffect, useMemo, useState } from "react";
import { useI18n } from "../shared/i18n/I18n";
import { useServices } from "./AppServices";

/** The home currency as a choice, never typed (DL-180): the codes the server accepts, each with its name in the app's
 * language ("EUR · Euro"). Until the list arrives, the chosen code is the only option. */
export function CurrencySelect({ value, onChange, ...field }: { value: string; onChange: (code: string) => void } & FieldProps) {
  const i18n = useI18n();
  const services = useServices();
  const [codes, setCodes] = useState<string[]>([value]);

  useEffect(() => {
    void services.setup.currencies().then((r) => r.ok && setCodes(r.data.currencies));
  }, [services]);

  const names = useMemo(() => new Intl.DisplayNames([i18n.language], { type: "currency" }), [i18n.language]);
  const options = codes.includes(value) ? codes : [value, ...codes];
  return (
    <select {...field} required value={value} onChange={(e) => onChange(e.target.value)}>
      {options.map((code) => {
        const name = names.of(code);
        return <option key={code} value={code}>{name && name !== code ? `${code} · ${name}` : code}</option>;
      })}
    </select>
  );
}
