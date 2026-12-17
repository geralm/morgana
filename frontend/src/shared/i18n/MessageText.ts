import { createContext, useContext } from "react";
import type { CardLanguage, CardValue } from "../../types/api";
import { cardsEn, type CardKey, type CardWords } from "./cards.en";
import { cardsEs } from "./cards.es";
import { MoneyFormatter } from "../MoneyFormatter";

/** Words what a card says (DL-171): the backend sends keys and values, this puts them in the owner's card
 * language (DL-48), which is the setting, not the browser's. Amounts and dates are written the way cards
 * always have been: "€1,234.50" and "3 Dec 2026" in English, "1.234,50 €" and "3 dic 2026" in Spanish. */
export class MessageText {
  private static readonly WORDS: Record<CardLanguage, CardWords> = { en: cardsEn, es: cardsEs };
  private static readonly MONTHS: Record<CardLanguage, string[]> = {
    en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    es: ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sept", "oct", "nov", "dic"],
  };
  private static readonly SYMBOLS: Record<string, string> = { EUR: "€", USD: "$", GBP: "£", JPY: "¥" };

  private readonly words: CardWords;
  private readonly exponents = new MoneyFormatter("en");

  constructor(readonly language: CardLanguage) {
    this.words = MessageText.WORDS[language] ?? cardsEn;
  }

  text(value: CardValue | null | undefined): string {
    if (value === null || value === undefined) return "";
    if (typeof value === "string") return value;
    if (typeof value === "number") return String(value);
    if ("key" in value) {
      const template = this.words[value.key as CardKey] ?? value.key;
      return template.replace(/\{(\w+)\}/g, (match, name: string) =>
        name in value.values ? this.text(value.values[name]) : match);
    }
    if ("money" in value) return this.money(value.money, value.currency);
    if ("date" in value) return this.date(value.date);
    return value.join.map((part) => this.text(part)).join(value.separator);
  }

  private money(minor: number | null, currency: string): string {
    if (minor === null) return this.words["amount.missing"];
    const places = this.exponents.exponent(currency);
    const digits = String(Math.abs(minor)).padStart(places + 1, "0");
    const whole = places === 0 ? digits : digits.slice(0, -places);
    const fraction = places === 0 ? "" : digits.slice(-places);
    const [group, point] = this.language === "en" ? [",", "."] : [".", ","];
    const number = (minor < 0 ? "-" : "") + whole.replace(/\B(?=(\d{3})+(?!\d))/g, group)
      + (fraction ? point + fraction : "");
    const symbol = MessageText.SYMBOLS[currency];
    if (symbol === undefined) return `${number} ${currency}`.trim();
    return this.language === "en" ? `${symbol}${number}` : `${number} ${symbol}`;
  }

  private date(iso: string): string {
    const [year, month, day] = iso.slice(0, 10).split("-").map(Number);
    return `${day} ${MessageText.MONTHS[this.language][(month ?? 1) - 1]} ${year}`;
  }
}

export const MessageTextContext = createContext<MessageText>(new MessageText("en"));

export function useMessageText(): MessageText {
  return useContext(MessageTextContext);
}
