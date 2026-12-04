import { useCallback, useEffect, useState } from "react";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { useI18n } from "../shared/i18n/I18n";
import type { ApiError, ChatMessage, MessageDoneEvent, Mode, ReviewCountEvent, TokenEvent } from "../types/api";
import { Composer } from "./Composer";
import { MessageList, type PendingReply } from "./MessageList";
import { ModeSwitcher } from "./ModeSwitcher";

const PAGE = 50;

/** The main screen (frontend.md §3): history, streaming replies, mode switcher, review-count badge.
 *
 * A sent message shows at once; the reply streams from `token` events. On `message_done` the
 * history is reloaded, so what is shown is what was stored (masked, INV-10).
 */
export function ChatScreen({ initialMode, onLogout, onSettings }: {
  initialMode: Mode;
  onLogout: () => void;
  onSettings: () => void;
}) {
  const i18n = useI18n();
  const services = useServices();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streams, setStreams] = useState<Record<string, string>>({});
  const [waiting, setWaiting] = useState<string[]>([]);
  const [mode, setMode] = useState<Mode>(initialMode);
  const [modeBusy, setModeBusy] = useState(false);
  const [reviews, setReviews] = useState(0);
  const [error, setError] = useState<ApiError | null>(null);

  const reload = useCallback(async () => {
    const page = await services.messages.page(PAGE);
    if (page.ok) {
      setMessages([...page.data.messages].reverse());
    }
  }, [services]);

  useEffect(() => {
    void reload();
    void services.review.openProposals().then((result) => result.ok && setReviews(result.data.proposals.length));
    const offToken = services.events.on("token", (data) => {
      const { message_id, delta } = data as TokenEvent;
      setStreams((current) => ({ ...current, [message_id]: (current[message_id] ?? "") + delta }));
    });
    const offDone = services.events.on("message_done", (data) => {
      const { message_id } = data as MessageDoneEvent;
      void reload().then(() => {
        setWaiting((current) => current.filter((id) => id !== message_id));
        setStreams(({ [message_id]: _done, ...rest }) => rest);
      });
    });
    const offReviews = services.events.on("review_count_changed", (data) => {
      setReviews((data as ReviewCountEvent).open);
    });
    return () => {
      offToken();
      offDone();
      offReviews();
    };
  }, [services, reload]);

  async function send(text: string): Promise<boolean> {
    setError(null);
    const result = await services.messages.send(text);
    if (!result.ok) {
      setError(result.error);
      return false;
    }
    const sent: ChatMessage = {
      id: result.data.message_id, role: "user", content: text, document_ids: [], cards: [],
      created_at: new Date().toISOString(),
    };
    setMessages((current) => [...current, sent]);
    setWaiting((current) => [...current, result.data.reply_id]);
    return true;
  }

  async function changeMode(next: Mode) {
    setModeBusy(true);
    setError(null);
    const result = await services.settings.setMode(next);
    setModeBusy(false);
    if (result.ok) {
      setMode(result.data.mode);
    } else {
      setError(result.error);
    }
  }

  async function logout() {
    await services.auth.logout();
    onLogout();
  }

  const pending: PendingReply[] = waiting.map((id) => ({ id, text: streams[id] ?? "" }));

  return (
    <div className="chat">
      <header className="chat-header">
        <h1>{i18n.t("app.title")}</h1>
        <ModeSwitcher mode={mode} disabled={modeBusy} onChange={(next) => void changeMode(next)} />
        <div className="row end">
          {reviews > 0 && (
            <button type="button" className="badge" onClick={onSettings}>
              {i18n.t("chat.reviews", { count: reviews })}
            </button>
          )}
          <button type="button" className="link" onClick={onSettings}>
            {i18n.t("chat.settings")}
          </button>
          <button type="button" className="link" onClick={() => void logout()}>
            {i18n.t("chat.logout")}
          </button>
        </div>
      </header>
      <section className="chat-body">
        <MessageList messages={messages} pending={pending} />
      </section>
      <footer className="chat-footer">
        <ErrorText error={error} />
        <Composer onSend={send} />
      </footer>
    </div>
  );
}
