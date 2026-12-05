import { useEffect, useRef } from "react";
import { Card } from "../cards/Card";
import type { CardTracker } from "../cards/CardTracker";
import { useI18n } from "../shared/i18n/I18n";
import type { ChatMessage, ReviewCard } from "../types/api";

export interface PendingReply {
  id: string;
  text: string; // streamed so far
}

/** Chat history, oldest first, each reply with its cards; newer versions of cards shown above come
 * after the history ("Updated below"); replies still streaming at the end (AD-15, frontend.md §5). */
export function MessageList({ messages, pending, cards, onCard, onAnswer }: {
  messages: ChatMessage[];
  pending: PendingReply[];
  cards: CardTracker;
  onCard: (card: ReviewCard) => void;
  onAnswer: (card: ReviewCard) => void;
}) {
  const i18n = useI18n();
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, pending, cards]);

  if (messages.length === 0 && pending.length === 0) {
    return <p className="muted empty">{i18n.t("chat.empty")}</p>;
  }
  const updated = cards.updated.map((id) => cards.newest(id)).filter((c): c is ReviewCard => c !== undefined);
  return (
    <ol className="messages" aria-live="polite">
      {messages.map((message) => (
        <li key={message.id} className={`entry ${message.role}`}>
          <div className={`bubble ${message.role}`}>{message.content}</div>
          {message.cards.map((card) => (
            <Card key={card.id} card={cards.first(card)} source="chat" outdated={cards.isOutdated(card)}
              onChanged={onCard} onAnswer={onAnswer} />
          ))}
        </li>
      ))}
      {updated.map((card) => (
        <li key={`updated-${card.id}`} className="entry assistant">
          <Card card={card} source="chat" onChanged={onCard} onAnswer={onAnswer} />
        </li>
      ))}
      {pending.map((reply) => (
        <li key={reply.id} className="entry assistant">
          <div className="bubble assistant streaming">{reply.text || i18n.t("chat.thinking")}</div>
        </li>
      ))}
      <div ref={end} />
    </ol>
  );
}
