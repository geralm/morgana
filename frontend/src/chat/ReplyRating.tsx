import { useEffect, useRef, useState } from "react";
import { useServices } from "../shell/AppServices";
import { Icon } from "../shared/Icon";
import { useI18n } from "../shared/i18n/I18n";
import { RATING_REASONS, type Rating, type RatingReason } from "../types/api";

/** 👍/👎 under a reply (DL-178), kept on this server with the reply. A 👎 offers optional reasons; tapping the
 * chosen thumb again clears it. A failed save puts back what was there. */
export function ReplyRating({ messageId, rating, reason }: {
  messageId: string;
  rating: Rating | null;
  reason: RatingReason | null;
}) {
  const i18n = useI18n();
  const services = useServices();
  const [current, setCurrent] = useState<{ rating: Rating | null; reason: RatingReason | null }>({ rating, reason });
  const [asking, setAsking] = useState(false);
  const [thanked, setThanked] = useState(false);
  const reasons = useRef<HTMLDivElement>(null);

  useEffect(() => {   // the reasons open below the last reply, behind the message box: bring them up
    if (asking) reasons.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [asking]);

  async function save(next: Rating | null, why: RatingReason | null): Promise<void> {
    const before = current;
    setCurrent({ rating: next, reason: why });
    const saved = await services.messages.rate(messageId, next, why);
    if (!saved.ok) {
      setCurrent(before);
      setAsking(false);
      return;
    }
    setThanked(next !== null);
    window.setTimeout(() => setThanked(false), 2000);
  }

  function thumb(value: Rating): void {
    const next = current.rating === value ? null : value;
    setAsking(next === -1);
    void save(next, null);
  }

  function because(why: RatingReason): void {
    setAsking(false);
    void save(-1, why);
  }

  return (
    <div className={`reply-rating${current.rating !== null || asking ? " chosen" : ""}`}>
      <div className="reply-rating-thumbs">
        <button type="button" className="icon-button" aria-pressed={current.rating === 1}
          aria-label={i18n.t("chat.rate.up")} title={i18n.t("chat.rate.up")} onClick={() => thumb(1)}>
          <Icon name="thumb" size={18} />
        </button>
        <button type="button" className="icon-button thumb-down" aria-pressed={current.rating === -1}
          aria-label={i18n.t("chat.rate.down")} title={i18n.t("chat.rate.down")} onClick={() => thumb(-1)}>
          <Icon name="thumb" size={18} />
        </button>
        {current.reason && !asking && <small className="muted">{i18n.t(`chat.rate.reason.${current.reason}`)}</small>}
        {thanked && !asking && <small className="muted reply-rating-thanks" role="status">{i18n.t("chat.rate.thanks")}</small>}
      </div>
      {asking && (
        <div ref={reasons} className="reply-rating-reasons" role="group" aria-label={i18n.t("chat.rate.why")}>
          <small className="muted">{i18n.t("chat.rate.why")}</small>
          {RATING_REASONS.map((why) => (
            <button key={why} type="button" className="chip" onClick={() => because(why)}>
              {i18n.t(`chat.rate.reason.${why}`)}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
