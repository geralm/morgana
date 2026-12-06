import { useState, type FormEvent } from "react";
import { useI18n } from "../shared/i18n/I18n";
import { Field } from "./Field";
import { useServices } from "./AppServices";
import { ErrorText } from "./ErrorText";

/** Password login (AD-17). The server sets an HttpOnly cookie; nothing is stored in the browser. */
export function LoginScreen({ onDone }: { onDone: () => void }) {
  const i18n = useI18n();
  const services = useServices();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const result = await services.auth.login(password);
    setBusy(false);
    setPassword("");
    if (result.ok) {
      onDone();
    } else if (result.error.code === "too_many_attempts") {
      setError(i18n.t("login.tooMany"));
    } else if (result.status === 401) {
      setError(i18n.t("login.wrong"));
    } else {
      setError(result.error.message || i18n.t("error.generic"));
    }
  }

  return (
    <main className="screen narrow">
      <h1>{i18n.t("app.title")}</h1>
      <form onSubmit={submit} className="form">
        <Field label={i18n.t("setup.password")}>
          <input type="password" autoComplete="current-password" required autoFocus value={password}
            onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <ErrorText error={error} />
        <button type="submit" className="primary" disabled={busy}>
          {i18n.t("login.submit")}
        </button>
      </form>
    </main>
  );
}
