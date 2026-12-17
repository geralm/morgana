// DL-176: every reason a failed AI provider call can give has its cause and each of its fixes worded in English and
// Spanish, so the "What can I do?" help is never blank or a bare key. Run with: pnpm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { PROVIDER_HELP } from "../src/chat/ProviderReasons.ts";
import { en } from "../src/shared/i18n/en.ts";
import { es } from "../src/shared/i18n/es.ts";

test("each provider reason has a cause and its fixes in both languages", () => {
  for (const [reason, fixes] of Object.entries(PROVIDER_HELP)) {
    const keys = [`providerHelp.${reason}.cause`, ...Array.from({ length: fixes }, (_, i) => `providerHelp.${reason}.fix${i + 1}`)];
    for (const key of keys) {
      assert.ok((en as Record<string, string>)[key], `en: ${key}`);
      assert.ok((es as Record<string, string>)[key], `es: ${key}`);
    }
    assert.equal((en as Record<string, string>)[`providerHelp.${reason}.fix${fixes + 1}`], undefined, `en: extra fix for ${reason}`);
  }
});
