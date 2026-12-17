import type { ReactNode } from "react";
import { useI18n } from "../shared/i18n/I18n";
import { BrandLogo } from "./BrandLogo";

/** The frame of the screens before the app (DL-176): the Morgana logo and "Finance Assistant" centred above one card
 * that holds the screen's form. Login, setup and provider setup share it, so they look the same. */
export function AuthFrame({ children }: { children: ReactNode }) {
  const i18n = useI18n();
  return (
    <main className="screen auth-frame">
      <div className="auth-brand">
        <BrandLogo height={48} />
        <p>{i18n.t("app.title")}</p>
      </div>
      <div className="card auth-card">{children}</div>
    </main>
  );
}
