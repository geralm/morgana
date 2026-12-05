import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useI18n } from "../shared/i18n/I18n";
import type { ReviewCard } from "../types/api";

const MAX_LENGTH = 4000;

/** Text input (FR-CAP-1). Enter sends; Shift+Enter adds a line. When answering a card in words
 * (FR-REV-4) the card is named above the box and sent with the message. Files and voice: Epics 4 and 8. */
export function Composer({ onSend, answering, onCancelAnswer }: {
  onSend: (text: string) => Promise<boolean>;
  answering: ReviewCard | null;
  onCancelAnswer: () => void;
}) {
  const i18n = useI18n();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (answering) {
      box.current?.focus();
    }
  }, [answering]);

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!text.trim() || busy) {
      return;
    }
    setBusy(true);
    const sent = await onSend(text);
    setBusy(false);
    if (sent) {
      setText("");
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void submit();
    }
  }

  return (
    <form className="composer-wrap" onSubmit={submit}>
      {answering && (
        <div className="answering row between">
          <span>{i18n.t("chat.answering", { title: answering.title })}</span>
          <button type="button" className="link" onClick={onCancelAnswer}>{i18n.t("chat.cancelAnswer")}</button>
        </div>
      )}
      <div className="composer">
        <textarea ref={box} rows={1} maxLength={MAX_LENGTH} value={text} placeholder={i18n.t("chat.placeholder")}
          aria-label={i18n.t("chat.placeholder")} onChange={(e) => setText(e.target.value)} onKeyDown={onKeyDown} />
        <button type="submit" className="primary" disabled={busy || !text.trim()}>
          {i18n.t("chat.send")}
        </button>
      </div>
    </form>
  );
}
