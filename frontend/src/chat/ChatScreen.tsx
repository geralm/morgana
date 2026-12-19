import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useServices } from "../shell/AppServices";
import { ErrorText } from "../shell/ErrorText";
import { Icon } from "../shared/Icon";
import { useI18n } from "../shared/i18n/I18n";
import { CardTracker } from "../cards/CardTracker";
import type {
  ActivityEvent, ApiError, CardEvent, ConversationUpdatedEvent, ChatMessage, MessageDoneEvent, Mode, ProgressEvent, ProgressStage, ReviewCard,
  TokenEvent,
} from "../types/api";
import { Composer } from "./Composer";
import { MessageList, type PendingReply } from "./MessageList";
import { UnprocessedContext } from "../unprocessed/UnprocessedNotice";
import { ProviderSettingsContext } from "./ProviderHelp";
import { ChatModeContext } from "../cards/PlanCard";

const PAGE = 50;

/** The main screen (frontend.md §3): history with cards, streaming replies, mode switcher, review-count badge.
 *
 * A sent message shows at once; the reply streams from `token` events. On `message_done` the
 * history is reloaded, so what is shown is what was stored (masked, INV-10). Cards follow
 * `card_created` / `card_updated` events (FR-DSH-5). Opening the chat asks for the review reminder (DL-50).
 */
export function ChatScreen({ initialMode, onUnprocessed, onProviders }: {
  initialMode: Mode;
  onUnprocessed: () => void;
  onProviders: () => void;   // DL-176: Settings › AI providers, from a failed reply's help
}) {
  const i18n = useI18n();
  const services = useServices();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streams, setStreams] = useState<Record<string, string>>({});
  const [waiting, setWaiting] = useState<string[]>([]);
  const [activity, setActivity] = useState<Record<string, string>>({});
  const [title, setTitle] = useState<string | null>(null);
  const [mode, setMode] = useState<Mode>(initialMode);
  const [modeBusy, setModeBusy] = useState(false);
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
    void services.review.remind().then((result) => result.ok && result.data.message && void reload());
    const offToken = services.events.on("token", (data) => {
      const { message_id, delta } = data as TokenEvent;
      setStreams((current) => ({ ...current, [message_id]: (current[message_id] ?? "") + delta }));
    });
    void services.messages.conversation().then((r) => r.ok && setTitle(r.data.title));
    const offTitle = services.events.on("conversation_updated",
      (data) => setTitle((data as ConversationUpdatedEvent).title));
    const offActivity = services.events.on("activity", (data) => {
      const { message_id, step } = data as ActivityEvent;
      setActivity((current) => ({ ...current, [message_id]: step }));
    });
    const offDone = services.events.on("message_done", (data) => {
      const { message_id } = data as MessageDoneEvent;
      refreshUnprocessed();
      void reload().then(() => {
        setWaiting((current) => current.filter((id) => id !== message_id));
        setStreams(({ [message_id]: _done, ...rest }) => rest);
        setActivity(({ [message_id]: _over, ...rest }) => rest);
      });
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
      offActivity();
      offTitle();
      offCreated();
      offToken();
      offDone();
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


  const pending: PendingReply[] = waiting.map((id) => ({ id, text: streams[id] ?? "", activity: activity[id] }));

  return (
    <div className="chat">
      <header className="chat-header">
        <ChatTitle title={title} onRenamed={setTitle} />
        {openUnprocessed.size > 0 && (
          <button type="button" className="badge warn" onClick={onUnprocessed}>
            {i18n.t("unprocessed.link", { count: openUnprocessed.size })}
          </button>
        )}
      </header>
      <section className="chat-body">
        <ChatModeContext.Provider value={setMode}>
        <ProviderSettingsContext.Provider value={onProviders}>
        <UnprocessedContext.Provider value={{ open: openUnprocessed, refresh: refreshUnprocessed, showList: onUnprocessed }}>
          <MessageList messages={messages} pending={pending} cards={cards} progress={progress} onCard={onCard}
            onAnswer={setAnswering} />
        </UnprocessedContext.Provider>
        </ProviderSettingsContext.Provider>
        </ChatModeContext.Provider>
      </section>
      <footer className="chat-footer">
        <ErrorText error={error} />
        <Composer onSend={send} answering={answering} onCancelAnswer={() => setAnswering(null)}
          voiceAvailable={voiceAvailable} mode={mode} modeBusy={modeBusy} onModeChange={(next) => void changeMode(next)} />
      </footer>
    </div>
  );
}

/** DL-184: the conversation's name; the pencil turns it into a field (Enter saves, Escape cancels). */
function ChatTitle({ title, onRenamed }: { title: string | null; onRenamed: (title: string) => void }) {
  const i18n = useI18n();
  const services = useServices();
  const [draft, setDraft] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (draft === null) return;
    const renamed = await services.messages.rename(draft);
    if (!renamed.ok) {
      setError(renamed.error);
      return;
    }
    onRenamed(renamed.data.title ?? draft);
    setDraft(null);
    setError(null);
  }

  if (draft !== null) {
    return (
      <form className="chat-title-form" onSubmit={(e) => void save(e)}>
        <input autoFocus maxLength={60} value={draft} aria-label={i18n.t("chat.rename")}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Escape") { setDraft(null); setError(null); } }} />
        <button type="submit" className="primary">{i18n.t("movements.save")}</button>
        <ErrorText error={error} />
      </form>
    );
  }
  return (
    <>
      <h1 className={`chat-title ${title ? "" : "muted"}`} title={title ?? undefined}>
        {title ?? i18n.t("chat.newConversation")}
      </h1>
      <button type="button" className="icon-button" aria-label={i18n.t("chat.rename")}
        onClick={() => setDraft(title ?? "")}><Icon name="pencil" size={18} /></button>
    </>
  );
}
