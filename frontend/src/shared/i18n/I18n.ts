import { createContext, useContext } from "react";
import { en, type MessageKey, type Messages } from "./en";

/** UI strings by language (frontend.md §2). The browser language picks the dictionary; English is the fallback. */
export class I18n {
  private readonly messages: Messages;

  constructor(
    readonly language: string,
    dictionaries: Record<string, Messages>,
  ) {
    this.messages = dictionaries[language] ?? en;
  }

  static fromBrowser(dictionaries: Record<string, Messages>): I18n {
    const language = (navigator.language || "en").slice(0, 2).toLowerCase();
    return new I18n(language in dictionaries ? language : "en", dictionaries);
  }

  t(key: MessageKey, values: Record<string, string | number> = {}): string {
    return this.messages[key].replace(/\{(\w+)\}/g, (match, name: string) =>
      name in values ? String(values[name]) : match,
    );
  }
}

export const I18nContext = createContext<I18n>(new I18n("en", { en }));

export function useI18n(): I18n {
  return useContext(I18nContext);
}
