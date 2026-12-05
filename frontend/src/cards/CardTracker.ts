import type { ReviewCard } from "../types/api";

/** Which version of each card the chat shows (frontend.md §5, FR-REV-5, FR-DSH-5).
 *
 * A card stays where it first appeared, in the version first seen. When a newer version arrives
 * (an event, a 409 answer) the first one becomes read-only "Updated below" and the newest is
 * appended at the end of the chat. Same-version updates (a decision) replace it in place.
 * Immutable: every change returns a new tracker.
 */
export class CardTracker {
  constructor(
    private readonly shown: Readonly<Record<string, ReviewCard>> = {},
    private readonly latest: Readonly<Record<string, ReviewCard>> = {},
    readonly updated: readonly string[] = [],
  ) {}

  /** History cards: kept as first seen; newer versions count as updates. */
  withHistory(cards: ReviewCard[]): CardTracker {
    return cards.reduce<CardTracker>((tracker, card) => tracker.with(card), this);
  }

  with(card: ReviewCard): CardTracker {
    const first = this.shown[card.id];
    const known = this.latest[card.id];
    if (known && known.version > card.version) {
      return this;
    }
    const latest = { ...this.latest, [card.id]: card };
    if (!first) {
      return new CardTracker({ ...this.shown, [card.id]: card }, latest, this.updated);
    }
    if (first.version === card.version) {
      return new CardTracker({ ...this.shown, [card.id]: card }, latest, this.updated);
    }
    const updated = this.updated.includes(card.id) ? this.updated : [...this.updated, card.id];
    return new CardTracker(this.shown, latest, updated);
  }

  /** The version shown where the card first appeared. */
  first(card: ReviewCard): ReviewCard {
    return this.shown[card.id] ?? card;
  }

  isOutdated(card: ReviewCard): boolean {
    const latest = this.latest[card.id];
    return latest !== undefined && latest.version > this.first(card).version;
  }

  newest(id: string): ReviewCard | undefined {
    return this.latest[id];
  }
}
