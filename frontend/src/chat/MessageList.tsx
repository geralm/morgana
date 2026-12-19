import { ProviderHelp } from "./ProviderHelp";
import { ReplyRating } from "./ReplyRating";
import { MarkdownText } from "../shared/markdown/MarkdownText";
import { ActivityWord } from "../shared/ActivityWord";
import { ThinkingDots } from "../shared/ThinkingDots";
import { FileSizeFormatter } from "../shared/FileSizeFormatter";
import { Icon } from "../shared/Icon";
import { Fragment, useEffect, useRef } from "react";
import { Card } from "../cards/Card";
import { ClassificationBatch } from "../cards/ClassificationBatch";
import { MessageAttachments } from "./MessageAttachments";
import type { CardTracker } from "../cards/CardTracker";
import { useI18n } from "../shared/i18n/I18n";
import type { AttachedFile, ChatMessage, ProgressStage, ProviderProblemAttachment, ReviewCard } from "../types/api";

export interface PendingReply {
  id: string;
  text: string; // streamed so far
  activity?: string | undefined; // DL-175: the latest step key, until the first word arrives
}

/** Chat history, oldest first, each reply with its cards; a newer version of a card shown above comes
 * after the message that was last when it arrived ("Updated below"); replies still streaming at the
 * end (AD-15, frontend.md §5). */
export function MessageList({ messages, pending, cards, progress, onCard, onAnswer }: {
  messages: ChatMessage[];
  pending: PendingReply[];
  cards: CardTracker;
  progress: Record<string, ProgressStage>;
  onCard: (card: ReviewCard) => void;
  onAnswer: (card: ReviewCard) => void;
}) {
  const i18n = useI18n();
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, pending, cards, progress]);

  const held = new Set(messages.flatMap((m) => m.cards.map((c) => c.id)));
  // A plan is held by every reply that submitted or revised it (DL-113): the latest of them shows it as it is now,
  // the earlier ones read-only, "Updated below".
  const planHolder: Record<string, string> = {};
  messages.forEach((m) => m.cards.forEach((c) => { if (c.type === "plan") planHolder[c.id] = m.id; }));
  if (messages.length === 0 && pending.length === 0) {
    return <p className="muted empty">{i18n.t("chat.empty")}</p>;
  }
  return (
    <ol className="messages" aria-live="polite">
      {messages.map((message) => (
        <Fragment key={message.id}>
          <li className={`entry ${message.role}`}>
            {message.files.length > 0 && (
              <ul className="attachments">
                {message.files.map((file) => (
                  <Attachment key={file.id} file={file} stage={progress[file.id]} />
                ))}
              </ul>
            )}
            {message.content && (message.role === "assistant"
              ? <AssistantBubble text={message.content} problem={providerProblem(message)} />
              : <div className={`bubble ${message.role}`}>{message.content}</div>)}
            {message.role === "assistant" && message.content && (
              <ReplyRating messageId={message.id} rating={message.rating ?? null} reason={message.rating_reason ?? null} />
            )}
            {(message.attachments?.length ?? 0) > 0 && <MessageAttachments attachments={message.attachments ?? []} />}
            {others(message.cards).map((card) => card.type === "plan" ? (
              <Card key={card.id} card={planHolder[card.id] === message.id ? cards.current(card) : card} source="chat"
                outdated={planHolder[card.id] !== message.id} onChanged={onCard} onAnswer={onAnswer} />
            ) : (
              <Card key={card.id} card={cards.first(card)} source="chat" outdated={cards.isOutdated(card)}
                onChanged={onCard} onAnswer={onAnswer} />
            ))}
            {classifications(message.cards).length > 0 && (
              <ClassificationBatch cards={classifications(message.cards).map((c) => cards.first(c))} source="chat"
                onChanged={onCard} isOutdated={(c) => cards.isOutdated(c)} />
            )}
          </li>
          {others(cards.createdAfter(message.id, held)).map((card) => (
            <li key={`created-${card.id}`} className="entry assistant">
              <Card card={card} source="chat" outdated={cards.isOutdated(card)} onChanged={onCard} onAnswer={onAnswer} />
            </li>
          ))}
          {classifications(cards.createdAfter(message.id, held)).length > 0 && (
            <li key={`created-batch-${message.id}`} className="entry assistant">
              <ClassificationBatch cards={classifications(cards.createdAfter(message.id, held))} source="chat"
                onChanged={onCard} isOutdated={(c) => cards.isOutdated(c)} />
            </li>
          )}
          {cards.updatesAfter(message.id).filter((card) => card.type !== "plan").map((card) => (
            <li key={`updated-${card.id}`} className="entry assistant">
              <Card card={card} source="chat" onChanged={onCard} onAnswer={onAnswer} />
            </li>
          ))}
        </Fragment>
      ))}
      {pending.map((reply) => (
        <li key={reply.id} className="entry assistant">
          {reply.text
            ? <MarkdownText className="bubble assistant streaming" text={reply.text} />
            : <div className="bubble assistant streaming"><ActivityWord step={reply.activity} /></div>}
        </li>
      ))}
      <div ref={end} />
    </ol>
  );
}

/** Classification cards of one message are shown together as one batch (FR-REV-6, DL-76). */
function classifications(list: ReviewCard[]): ReviewCard[] {
  return list.filter((c) => c.kind === "classification");
}

function others(list: ReviewCard[]): ReviewCard[] {
  return list.filter((c) => c.kind !== "classification");
}

/** A photo, PDF or voice note the owner sent (FR-CAP-3): it opens or plays the original; while it is read, its
 * stage (NFR-10). A non-financial input that was not kept shows only its name (FR-CAP-4).
 * DL-184: a photo or PDF is a wide card, as chat apps show uploads: a preview or the file icon, then the name, the
 * kind and the size. */
function Attachment({ file, stage }: { file: AttachedFile; stage: ProgressStage | undefined }) {
  const i18n = useI18n();
  const url = `/api/documents/${encodeURIComponent(file.id)}/file`;
  if (file.kept === false) {
    return <li className="attachment"><span className="file-chip muted">🗑 {file.filename} · {i18n.t("chat.files.notKept")}</span></li>;
  }
  if (file.kind === "voice") {
    return (
      <li className="attachment voice">
        <audio controls preload="none" src={url} aria-label={file.filename} />
        {stage && stage !== "done" && <span className="muted stage">{i18n.t(`chat.stage.${stage}`)} <ThinkingDots /></span>}
      </li>
    );
  }
  const details = [i18n.t(file.kind === "photo" ? "chat.files.kind.photo" : "chat.files.kind.pdf"),
    file.size_bytes ? new FileSizeFormatter(i18n.language).format(file.size_bytes) : null].filter(Boolean).join(" · ");
  return (
    <li className="attachment">
      <a className="file-card" href={url} target="_blank" rel="noopener noreferrer"
        aria-label={i18n.t("chat.files.open", { name: file.filename })}>
        {file.kind === "photo"
          // keyed by stage: a photo shown before it was stored loads again once it is
          ? <img key={stage ?? "stored"} src={url} alt="" className="file-card-preview" loading="lazy" />
          : <span className="file-card-icon"><Icon name="file" size={26} /></span>}
        <span className="file-card-text">
          <strong>{file.filename}</strong>
          <small className="muted">{details}</small>
          {stage && stage !== "done" && <small className="muted stage">{i18n.t(`chat.stage.${stage}`)} <ThinkingDots /></small>}
        </span>
      </a>
    </li>
  );
}

/** DL-176: why the AI provider failed this reply, when it did. */
function providerProblem(message: ChatMessage): ProviderProblemAttachment | undefined {
  return message.attachments?.find((a): a is ProviderProblemAttachment => a.type === "provider_problem");
}

/** An assistant reply; a reply the AI provider failed holds its "Help ›" in the same bubble (DL-176). */
function AssistantBubble({ text, problem }: { text: string; problem?: ProviderProblemAttachment }) {
  if (!problem) return <MarkdownText className="bubble assistant" text={text} />;
  return (
    <div className="bubble assistant">
      <MarkdownText text={text} />
      <ProviderHelp problem={problem} />
    </div>
  );
}
