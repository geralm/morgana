import changelogText from "./CHANGELOG.md?raw";

/** DL-184: the changes of each release, bundled at build time and shown under the Terms of Use. The `# ` title line is
 * left out: the settings section gives its own heading. */
export const changelog = changelogText.replace(/^# .*\n+/, "");
