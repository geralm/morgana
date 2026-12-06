import type { ReviewCard } from "../types/api";

/** Which version of each card the chat shows (frontend.md §5, FR-REV-5, FR-DSH-5).
 *
 * A card stays where it first appeared, in the version first seen. When a newer version arrives
 * (an event, a 409 answer) the first one becomes read-only "Updated below" and the newest is shown
 * after the message that was last at that moment (`anchor`), so later messages come after it.
 * Same-version updates (a decision) replace it in place. A new card that no message holds (one born from a tap,
 * e.g. the pending values after approving a receipt) shows after the message that was last when it arrived.
 * Immutable: every change returns a new tracker.
 */
export class CardTracker {
  constructor(
    private readonly shown: Readonly<Record<string, ReviewCard>> = {},
    private readonly latest: Readonly<Record<string, ReviewCard>> = {},
    readonly updated: readonly { id: string; anchor: string | null }[] = [],
    private readonly created: readonly { id: string; anchor: string | null }[] = [],
  ) {}

  /** `card_created` (api.md §3): a new card in the chat. */
  withCreated(card: ReviewCard, anchor: string | null): CardTracker {
    const next = this.with(card, anchor);
    if (this.created.some((c) => c.id === card.id)) {
      return next;
    }
    return new CardTracker(next.shown, next.latest, next.updated, [...this.created, { id: card.id, anchor }]);
  }

  /** New cards to show after the message `anchor` that no message holds (`held`: card ids in messages). */
  createdAfter(anchor: string | null, held: ReadonlySet<string>): ReviewCard[] {
    return this.created.filter((c) => c.anchor === anchor && !held.has(c.id))
      .map((c) => this.shown[c.id]).filter((c): c is ReviewCard => !!c);
  }

  /** History cards: kept as first seen; newer versions count as updates. */
  withHistory(cards: ReviewCard[], anchor: string | null): CardTracker {
    return cards.reduce<CardTracker>((tracker, card) => tracker.with(card, anchor), this);
  }

  with(card: ReviewCard, anchor: string | null): CardTracker {
    const first = this.shown[card.id];
    const known = this.latest[card.id];
    if (known && known.version > card.version) {
      return this;
    }
    const latest = { ...this.latest, [card.id]: card };
    if (!first) {
      return new CardTracker({ ...this.shown, [card.id]: card }, latest, this.updated, this.created);
    }
    if (first.version === card.version) {
      return new CardTracker({ ...this.shown, [card.id]: card }, latest, this.updated, this.created);
    }
    const updated = this.updated.some((u) => u.id === card.id) ? this.updated : [...this.updated, { id: card.id, anchor }];
    return new CardTracker(this.shown, latest, updated, this.created);
  }

  /** The newest version known. */
  current(card: ReviewCard): ReviewCard {
    return this.latest[card.id] ?? card;
  }

  /** The version shown where the card first appeared. */
  first(card: ReviewCard): ReviewCard {
    return this.shown[card.id] ?? card;
  }

  isOutdated(card: ReviewCard): boolean {
    const latest = this.latest[card.id];
    return latest !== undefined && latest.version > this.first(card).version;
  }

  /** Newer versions to show after the message `anchor` (null: before any message). */
  updatesAfter(anchor: string | null): ReviewCard[] {
    return this.updated.filter((u) => u.anchor === anchor).map((u) => this.latest[u.id]).filter((c): c is ReviewCard => !!c);
  }
}
