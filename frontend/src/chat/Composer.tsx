import { useState, type FormEvent, type KeyboardEvent } from "react";
import { useI18n } from "../shared/i18n/I18n";

const MAX_LENGTH = 4000;

/** Text input (FR-CAP-1). Enter sends; Shift+Enter adds a line. Files and voice arrive in Epics 4 and 8. */
export function Composer({ onSend }: { onSend: (text: string) => Promise<boolean> }) {
  const i18n = useI18n();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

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
    <form className="composer" onSubmit={submit}>
      <textarea rows={1} maxLength={MAX_LENGTH} value={text} placeholder={i18n.t("chat.placeholder")}
        aria-label={i18n.t("chat.placeholder")} onChange={(e) => setText(e.target.value)} onKeyDown={onKeyDown} />
      <button type="submit" className="primary" disabled={busy || !text.trim()}>
        {i18n.t("chat.send")}
      </button>
    </form>
  );
}
