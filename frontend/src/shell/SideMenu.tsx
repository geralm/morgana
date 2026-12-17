import { TermsNotice } from "../legal/TermsNotice";
import { useEffect, useState, type ReactNode } from "react";
import { useI18n } from "../shared/i18n/I18n";
import { useLiveRefresh } from "../shared/LiveRefresh";
import type { ReviewCountEvent } from "../types/api";
import { useServices } from "./AppServices";
import { BrandLogo } from "./BrandLogo";
import { Icon, type IconName } from "../shared/Icon";

export type Place = "chat" | "dashboard" | "catalog" | "review" | "unprocessed" | "settings";

const PLACES: { place: Place; icon: IconName }[] = [
  { place: "chat", icon: "chat" }, { place: "dashboard", icon: "dashboard" }, { place: "catalog", icon: "catalog" },
  { place: "review", icon: "review" },
  { place: "unprocessed", icon: "unprocessed" }, { place: "settings", icon: "settings" },
];

/** DL-118: the side menu, an icon and a name per place, with the open review and unprocessed counts. On narrow
 * screens it is a drawer opened from the top bar; on wide screens it stays open beside the page. */
export function AppLayout({ current, onGo, onLogout, children }: {
  current: Place;
  onGo: (place: Place) => void;
  onLogout: () => void;
  children: ReactNode;
}) {
  const i18n = useI18n();
  const services = useServices();
  const [open, setOpen] = useState(false);
  const [reviews, setReviews] = useState(0);
  const [unprocessed, setUnprocessed] = useState(0);

  const loadUnprocessed = () => {
    void services.unprocessed.list("open").then((r) => r.ok && setUnprocessed(r.data.open_count));
  };
  useLiveRefresh(["unprocessed_item"], loadUnprocessed);
  useEffect(() => {
    void services.review.list().then((r) => r.ok && setReviews(r.data.cards.length));
    loadUnprocessed();
    return services.events.on("review_count_changed", (data) => setReviews((data as ReviewCountEvent).open));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [services]);

  // DL-148: the dashboard's badge is everything that needs the owner: open cards plus unprocessed items
  const counts: Partial<Record<Place, number>> = { dashboard: reviews + unprocessed, review: reviews, unprocessed };
  function go(place: Place) {
    setOpen(false);
    onGo(place);
  }
  async function logout() {
    await services.auth.logout();
    onLogout();
  }

  return (
    <div className={`app-layout ${open ? "menu-open" : ""}`}>
      <nav className="side-menu" aria-label={i18n.t("menu.label")}>
        <div className="side-menu-head row between">
          <div className="brand">
            <button type="button" className="brand-link" aria-label={i18n.t("menu.chat")} onClick={() => go("chat")}>
              <BrandLogo height={30} />
            </button>
            <span className="brand-name">{i18n.t("app.title")}</span>
          </div>
          <button type="button" className="icon-button menu-close" aria-label={i18n.t("menu.close")}
            onClick={() => setOpen(false)}><Icon name="close" /></button>
        </div>
        <ul>
          {PLACES.map(({ place, icon }) => (
            <li key={place}>
              <button type="button" className={`menu-item ${current === place ? "current" : ""}`}
                aria-current={current === place ? "page" : undefined} onClick={() => go(place)}>
                <Icon name={icon} />
                <span>{i18n.t(`menu.${place}`)}</span>
                {(counts[place] ?? 0) > 0 && <span className={`count ${place === "unprocessed" ? "warn" : ""}`}>{counts[place]}</span>}
              </button>
            </li>
          ))}
        </ul>
        <button type="button" className="menu-item logout" onClick={() => void logout()}>
          <Icon name="logout" /><span>{i18n.t("chat.logout")}</span>
        </button>
      </nav>
      {open && <button type="button" className="menu-backdrop" aria-label={i18n.t("menu.close")} onClick={() => setOpen(false)} />}
      <div className="app-content">
        <header className="app-topbar">
          <button type="button" className="icon-button" aria-label={i18n.t("menu.open")} aria-expanded={open}
            onClick={() => setOpen(true)}><Icon name="menu" /></button>
          <strong>{i18n.t(`menu.${current}`)}</strong>
          {reviews > 0 && <button type="button" className="count-chip" onClick={() => go("review")}
            aria-label={i18n.t("chat.reviews", { count: reviews })}>{reviews}</button>}
        </header>
        <TermsNotice />
        <div className="app-main">{children}</div>
      </div>
    </div>
  );
}
