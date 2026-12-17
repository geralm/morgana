import { useEffect, useState, type FormEvent } from "react";
import { useI18n } from "../../shared/i18n/I18n";
import type { ApiError, CurrentUser } from "../../types/api";
import { useServices } from "../AppServices";
import { ErrorText } from "../ErrorText";
import { Field } from "../Field";

const MIN_PASSWORD = 8;

/** Settings › Profile and login (DL-173): the user's email (the login name), display name and password. Changing
 * the email asks for the current password; a new password logs out the other devices. */
export function ProfileSection() {
  const i18n = useI18n();
  const services = useServices();
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [current, setCurrent] = useState("");
  const [profileNote, setProfileNote] = useState<ApiError | string | null>(null);
  const [saved, setSaved] = useState(false);
  const [oldPassword, setOldPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [passwordNote, setPasswordNote] = useState<ApiError | string | null>(null);
  const [changed, setChanged] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void services.auth.me().then((result) => {
      if (!result.ok) return;
      setUser(result.data);
      setEmail(result.data.email ?? "");
      setName(result.data.display_name ?? "");
    });
  }, [services]);

  const emailChanged = user !== null && email.trim().toLowerCase() !== (user.email ?? "");

  function explain(error: ApiError): ApiError | string {
    if (error.code === "wrong_password") return i18n.t("profile.wrongPassword");
    if (error.code === "email_taken") return i18n.t("profile.emailTaken");
    return error;
  }

  async function saveProfile(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProfileNote(null);
    setSaved(false);
    const result = await services.auth.updateMe({
      display_name: name.trim() || null,
      ...(emailChanged ? { email, current_password: current } : {}),
    });
    setBusy(false);
    if (!result.ok) {
      setProfileNote(explain(result.error));
      return;
    }
    setUser(result.data);
    setEmail(result.data.email ?? "");
    setCurrent("");
    setSaved(true);
  }

  async function savePassword(event: FormEvent) {
    event.preventDefault();
    setChanged(false);
    if (newPassword !== repeat) {
      setPasswordNote(i18n.t("setup.passwordMismatch"));
      return;
    }
    setBusy(true);
    setPasswordNote(null);
    const result = await services.auth.changePassword(oldPassword, newPassword);
    setBusy(false);
    if (!result.ok) {
      setPasswordNote(explain(result.error));
      return;
    }
    setOldPassword("");
    setNewPassword("");
    setRepeat("");
    setChanged(true);
  }

  if (user === null) return null;
  return (
    <section className="card">
      <h2>{i18n.t("profile.title")}</h2>
      {user.email === null && <p className="warning">{i18n.t("profile.noEmail")}</p>}
      <form onSubmit={saveProfile} className="form">
        <Field label={i18n.t("profile.email")}>
          <input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        {emailChanged && (
          <Field label={i18n.t("profile.currentPassword")} hint={i18n.t("profile.currentPasswordHint")}>
            <input type="password" autoComplete="current-password" required value={current}
              onChange={(e) => setCurrent(e.target.value)} />
          </Field>
        )}
        <Field label={i18n.t("profile.name")} hint={i18n.t("profile.nameHint")}>
          <input type="text" autoComplete="name" maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <ErrorText error={profileNote} />
        {saved && <p className="muted" role="status">{i18n.t("profile.saved")}</p>}
        <div className="row end">
          <button type="submit" className="primary" disabled={busy}>{i18n.t("profile.save")}</button>
        </div>
      </form>
      <h3>{i18n.t("profile.passwordTitle")}</h3>
      <form onSubmit={savePassword} className="form">
        <Field label={i18n.t("profile.currentPassword")}>
          <input type="password" autoComplete="current-password" required value={oldPassword}
            onChange={(e) => setOldPassword(e.target.value)} />
        </Field>
        <Field label={i18n.t("profile.newPassword")} hint={i18n.t("setup.passwordHint")}>
          <input type="password" autoComplete="new-password" required minLength={MIN_PASSWORD} value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)} />
        </Field>
        <Field label={i18n.t("profile.repeat")}>
          <input type="password" autoComplete="new-password" required value={repeat}
            onChange={(e) => setRepeat(e.target.value)} />
        </Field>
        <ErrorText error={passwordNote} />
        {changed && <p className="muted" role="status">{i18n.t("profile.passwordChanged")}</p>}
        <div className="row end">
          <button type="submit" disabled={busy}>{i18n.t("profile.changePassword")}</button>
        </div>
      </form>
    </section>
  );
}
