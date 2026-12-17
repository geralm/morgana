import { useEffect, useState } from "react";
import { useI18n } from "../../shared/i18n/I18n";
import { useServices } from "../AppServices";
import { FeedbackDialog } from "./FeedbackDialog";

/** Settings › Support and feedback (DL-175): one button that opens the stars-and-words dialog. Off when this instance
 * has no feedback relay set up. */
export function SupportSection() {
  const i18n = useI18n();
  const services = useServices();
  const [available, setAvailable] = useState<boolean | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    void services.feedback.status().then((r) => setAvailable(r.ok && r.data.available));
  }, [services]);

  return (
    <section className="card">
      <h2>{i18n.t("support.title")}</h2>
      <p>{i18n.t("support.intro")}</p>
      {available === false && <p className="muted">{i18n.t("support.off")}</p>}
      <button type="button" className="primary" disabled={!available} onClick={() => setOpen(true)}>
        {i18n.t("support.feedback")}
      </button>
      <FeedbackDialog open={open} onClose={() => setOpen(false)} />
    </section>
  );
}
