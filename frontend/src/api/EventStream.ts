/** SSE client for `GET /api/events` (api.md §3, AD-15).
 *
 * The browser's EventSource reconnects by itself after network drops and sends `Last-Event-ID`,
 * so missed events are replayed. When the server refuses the stream (for example after logout)
 * the EventSource closes; this class then retries every few seconds, resuming from the last id.
 * A server `error` event with code `unauthorized` stops the stream for good.
 */
export type EventHandler = (data: unknown) => void;

export class EventStream {
  private static readonly RETRY_MS = 3000;
  private source: EventSource | null = null;
  private lastId: string | null = null;
  private retryTimer: number | null = null;
  private readonly handlers = new Map<string, Set<EventHandler>>();
  private unauthorizedListener: (() => void) | null = null;

  on(type: string, handler: EventHandler): () => void {
    const known = this.handlers.has(type);
    const set = this.handlers.get(type) ?? new Set<EventHandler>();
    set.add(handler);
    this.handlers.set(type, set);
    if (!known && this.source !== null) {
      this.listen(this.source, type);   // a view opened after the stream (e.g. the dashboard) still hears its events
    }
    return () => set.delete(handler);
  }

  onUnauthorized(listener: () => void): void {
    this.unauthorizedListener = listener;
  }

  open(): void {
    this.close();
    const url = this.lastId === null ? "/api/events" : `/api/events?last_event_id=${encodeURIComponent(this.lastId)}`;
    const source = new EventSource(url);
    this.source = source;
    for (const type of this.handlers.keys()) {
      this.listen(source, type);
    }
    source.addEventListener("error", (event) => {
      if (event instanceof MessageEvent) {
        this.remember(event);
        const data = this.parse(event.data) as { code?: string } | null;
        this.dispatch("error", data);
        if (data?.code === "unauthorized") {
          this.close();
          this.unauthorizedListener?.();
        }
        return;
      }
      if (source.readyState === EventSource.CLOSED) {
        this.scheduleRetry();
      }
    });
  }

  close(): void {
    if (this.retryTimer !== null) {
      window.clearTimeout(this.retryTimer);
      this.retryTimer = null;
    }
    this.source?.close();
    this.source = null;
  }

  private listen(source: EventSource, type: string): void {
    if (type === "error") {
      return; // handled in open(): it shares its name with connection errors
    }
    source.addEventListener(type, (event) => {
      const message = event as MessageEvent<string>;
      this.remember(message);
      this.dispatch(type, this.parse(message.data));
    });
  }

  private dispatch(type: string, data: unknown): void {
    for (const handler of this.handlers.get(type) ?? []) {
      handler(data);
    }
  }

  private remember(event: MessageEvent): void {
    if (event.lastEventId) {
      this.lastId = event.lastEventId;
    }
  }

  private parse(data: string): unknown {
    try {
      return JSON.parse(data);
    } catch {
      return null;
    }
  }

  private scheduleRetry(): void {
    this.close();
    this.retryTimer = window.setTimeout(() => this.open(), EventStream.RETRY_MS);
  }
}
