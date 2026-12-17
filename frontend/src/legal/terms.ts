import termsText from "./TERMS.md?raw";
import { TermsDocument } from "./TermsDocument";

/** The Terms of Use this build shows and records as accepted (DL-177), bundled at build time. */
export const terms = new TermsDocument(termsText);

/** The repository, where LICENSE.md and TRADEMARKS.md are published. */
export const REPOSITORY_URL = "https://github.com/geralm/jp-morgana";
