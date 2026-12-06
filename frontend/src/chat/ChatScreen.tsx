import { useCallback, useEffect, useRef, useState } from "react";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { useI18n } from "../shared/i18n/I18n";
import { CardTracker } from "../cards/CardTracker";
import type {
  ApiError, CardEvent, ChatMessage, MessageDoneEvent, Mode, ProgressEvent, ProgressStage, ReviewCard,
  ReviewCountEvent, TokenEvent,
} from "../types/api";
import { Composer } from "./Composer";
import { MessageList, type PendingReply } from "./MessageList";
import { ModeSwitcher } from "./ModeSwitcher";
import { UnprocessedContext } from "../unprocessed/UnprocessedNotice";
import { ChatModeContext } from "../cards/PlanCard";

const PAGE = 50;

/** The main screen (frontend.md §3): history with cards, streaming replies, mode switcher, review-count badge.
 *
 * A sent message shows at once; the reply streams from `token` events. On `message_done` the
 * history is reloaded, so what is shown is what was stored (masked, INV-10). Cards follow
 * `card_created` / `card_updated` events (FR-DSH-5). Opening the chat asks for the review reminder (DL-50).
 */
export function ChatScreen({ initialMode, onLogout, onSettings, onReview, onUnprocessed }: {
  initialMode: Mode;
  onLogout: () => void;
  onSettings: () => void;
  onReview: () => void;
  onUnprocessed: () => void;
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
  const [cards, setCards] = useState(new CardTracker());
  const [answering, setAnswering] = useState<ReviewCard | null>(null);
  const [progress, setProgress] = useState<Record<string, ProgressStage>>({});
  const [openUnprocessed, setOpenUnprocessed] = useState<Set<string>>(new Set());
  const [voiceAvailable, setVoiceAvailable] = useState(false);
  const refreshUnprocessed = useCallback(() => {
    void services.unprocessed.list("open").then((r) => r.ok && setOpenUnprocessed(new Set(r.data.items.map((i) => i.id))));
  }, [services]);
  const lastMessage = useRef<string | null>(null);
  lastMessage.current = messages.length > 0 ? messages[messages.length - 1]!.id : null;
  const onCard = useCallback((card: ReviewCard) => setCards((tracker) => tracker.with(card, lastMessage.current)), []);

  const reload = useCallback(async () => {
    const page = await services.messages.page(PAGE);
    if (page.ok) {
      const ordered = [...page.data.messages].reverse();
      setMessages(ordered);
      // A newer version found in history is an update this window missed: it goes after the latest message.
      const anchor = ordered.length > 0 ? ordered[ordered.length - 1]!.id : null;
      setCards((tracker) => tracker.withHistory(ordered.flatMap((m) => m.cards), anchor));
    }
  }, [services]);

  useEffect(() => {
    void reload();
    refreshUnprocessed();
    void services.setup.status().then((r) => r.ok && setVoiceAvailable(r.data.capabilities_configured.includes("transcription")));
    void services.review.list().then((result) => result.ok && setReviews(result.data.cards.length));
    void services.review.remind().then((result) => result.ok && result.data.message && void reload());
    const offToken = services.events.on("token", (data) => {
      const { message_id, delta } = data as TokenEvent;
      setStreams((current) => ({ ...current, [message_id]: (current[message_id] ?? "") + delta }));
    });
    const offDone = services.events.on("message_done", (data) => {
      const { message_id } = data as MessageDoneEvent;
      refreshUnprocessed();
      void reload().then(() => {
        setWaiting((current) => current.filter((id) => id !== message_id));
        setStreams(({ [message_id]: _done, ...rest }) => rest);
      });
    });
    const offReviews = services.events.on("review_count_changed", (data) => {
      setReviews((data as ReviewCountEvent).open);
    });
    const offCard = services.events.on("card_updated", (data) => onCard((data as CardEvent).card));
    // api.md §3: a card born from a tap (e.g. the pending values after approving a receipt) has no message of its own
    const offCreated = services.events.on("card_created",
      (data) => setCards((tracker) => tracker.withCreated((data as CardEvent).card, lastMessage.current)));
    const offProgress = services.events.on("progress", (data) => {
      const { document_id, stage } = data as ProgressEvent;
      setProgress((current) => ({ ...current, [document_id]: stage }));
    });
    return () => {
      offProgress();
      offCreated();
      offToken();
      offDone();
      offReviews();
      offCard();
    };
  }, [services, reload, onCard]);

  async function send(text: string, files: File[]): Promise<boolean> {
    setError(null);
    const result = await services.messages.send(text, files, answering?.id);
    if (!result.ok) {
      setError(result.error);
      return false;
    }
    setAnswering(null);
    const sent: ChatMessage = {
      id: result.data.message_id, role: "user", content: text, document_ids: result.data.document_ids, cards: [],
      files: result.data.document_ids.map((id, i) => ({
        id, filename: files[i]?.name ?? "", mime_type: files[i]?.type ?? "",
        kind: files[i]?.type === "application/pdf" ? "pdf" : files[i]?.type.startsWith("audio/") ? "voice" : "photo",
      })),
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
          {openUnprocessed.size > 0 && (
            <button type="button" className="badge warn" onClick={onUnprocessed}>
              {i18n.t("unprocessed.link", { count: openUnprocessed.size })}
            </button>
          )}
          {reviews > 0 && (
            <button type="button" className="badge" onClick={onReview}>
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
        <ChatModeContext.Provider value={setMode}>
        <UnprocessedContext.Provider value={{ open: openUnprocessed, refresh: refreshUnprocessed, showList: onUnprocessed }}>
          <MessageList messages={messages} pending={pending} cards={cards} progress={progress} onCard={onCard}
            onAnswer={setAnswering} />
        </UnprocessedContext.Provider>
        </ChatModeContext.Provider>
      </section>
      <footer className="chat-footer">
        <ErrorText error={error} />
        <Composer onSend={send} answering={answering} onCancelAnswer={() => setAnswering(null)}
          voiceAvailable={voiceAvailable} />
      </footer>
    </div>
  );
}
