import { useEffect, useRef } from "react";
import { useI18n } from "../shared/i18n/I18n";
import type { ChatMessage } from "../types/api";

export interface PendingReply {
  id: string;
  text: string; // streamed so far
}

/** Chat history, oldest first, with replies still streaming at the end (AD-15). */
export function MessageList({ messages, pending }: { messages: ChatMessage[]; pending: PendingReply[] }) {
  const i18n = useI18n();
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, pending]);

  if (messages.length === 0 && pending.length === 0) {
    return <p className="muted empty">{i18n.t("chat.empty")}</p>;
  }
  return (
    <ol className="messages" aria-live="polite">
      {messages.map((message) => (
        <li key={message.id} className={`bubble ${message.role}`}>
          {message.content}
        </li>
      ))}
      {pending.map((reply) => (
        <li key={reply.id} className="bubble assistant streaming">
          {reply.text || i18n.t("chat.thinking")}
        </li>
      ))}
      <div ref={end} />
    </ol>
  );
}
