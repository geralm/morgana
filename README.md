<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/morgana-logo-dark.svg">
  <img alt="Morgana" src="docs/images/morgana-logo-light.svg" width="360">
</picture>

<a href="https://github.com/geralm/morgana/releases/latest"><img alt="Download for macOS" src="https://img.shields.io/badge/Download_for_macOS-Apple_silicon-CE87D6?style=for-the-badge&logo=apple&logoColor=white&labelColor=100D14"></a>
&nbsp;
<a href="https://github.com/geralm/morgana/releases/latest"><img alt="Download for Windows" src="https://img.shields.io/badge/Download_for_Windows-10_and_11-CE87D6?style=for-the-badge&logo=data:image/svg%2bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAxNiAxNiI+PHBhdGggZmlsbD0id2hpdGUiIGQ9Ik0wIDBoNy41djcuNUgwek04LjUgMEgxNnY3LjVIOC41ek0wIDguNWg3LjVWMTZIMHpNOC41IDguNUgxNlYxNkg4LjV6Ii8+PC9zdmc+&labelColor=100D14"></a>

**The problem:** Receipts pile up on paper and in phone photos. Typing them into a spreadsheet takes time, so you
rarely know where your money goes.

**The solution:** Send Morgana a photo, a PDF or a voice note. It records each purchase and answers questions like
*"How much did I spend on food this month?"* Free · runs on your computer · your records stay with you.

**This is an early test version.** It makes mistakes, so check the figures that matter to you.

</div>

<p align="center"><img alt="Asking Morgana when some clothes were bought: it answers with the shops and dates, then the dashboard shows the month's spending" src="docs/images/morgana-chat.gif" width="760"></p>

## Install

| Your computer | The file you need |
| --- | --- |
| Windows 10 or 11 (64-bit) | the one ending in `.exe` |
| Mac with an M chip (M1 or newer), macOS 14+ | the one ending in `.dmg` |
| Intel Mac, Linux or a server | see [For experienced users](#for-experienced-users) |

Both are on the [download page](https://github.com/geralm/morgana/releases/latest), under **Assets**. The download is
about 1 GB. You also need an **AI key**: a password that lets Morgana use an AI service. If someone invited you to
test Morgana, ask them for one.

Your computer shows a warning the first time, because Morgana isn't registered with Apple or Microsoft yet.

### Windows

1. Download the `.exe` file and open it.
2. If "Windows protected your PC" appears, click **More info › Run anyway**.
3. Open Morgana from the Start menu.

### Mac

1. Download the `.dmg` file, open it, agree to the license and drag Morgana to **Applications**.
2. Open the **Terminal** app, paste this line and press Enter. You do this only once; without it, macOS says Morgana
   is "damaged".
   ```sh
   xattr -dr com.apple.quarantine /Applications/Morgana.app
   ```
3. Open Morgana.

### First thing to try

1. Follow the first screens: your email and a password, your currency, and your AI key.
2. Send a photo of a receipt and check what Morgana read.
3. Ask: *"How much did I spend this month?"*

### For experienced users

<details>
<summary>Docker, updates, phone access and developer docs</summary>

You need [Docker](https://docs.docker.com/get-docker/) with Compose.

```sh
git clone https://github.com/geralm/morgana.git && cd morgana
docker compose up --build -d
```

Then open **<http://localhost:8080>**.

- **Update:** `git pull && docker compose up --build -d`
- **Stop:** `docker compose down` (your data stays)
- **Never run** `docker compose down -v`: it deletes your data.
- **From your phone:** put it behind HTTPS, for example with `tailscale serve --bg 8080`.
- **AI providers:** OpenAI, Anthropic, or a model you run yourself (any OpenAI-compatible endpoint).
- **Developer docs:** [`docs/`](docs/engineering/README.md), [`AGENTS.md`](AGENTS.md) and
  [Contributing](CONTRIBUTING.md).

</details>

## FAQ

**Why Morgana?**
Keeping receipts is painful: paper piles up, photos get lost in WhatsApp, and spreadsheets take too much time.
Send Morgana a photo, a PDF or a voice note, and ask in plain words: *"How much did I spend on food this month?"*

**Is it free?**
Yes, Morgana is free, with no payments or subscriptions. You connect your own AI provider (OpenAI, Anthropic or a
model you run yourself), and that provider charges you directly for what you use.

**Why is it free?**
I built Morgana to solve a problem I had, and I want to share it. All the code is public, and I don't plan to make
money from it.

**Is it safe to ignore the warning?**
Only for a file downloaded from this project's download page. The warning means Apple or Microsoft doesn't know the
app yet. To check your file, compare it with `SHA256SUMS` on the same page.

**Can the AI get it wrong?**
Yes. It can misread a receipt or misunderstand a question. You can correct any record, and undo changes.

**Where is my data?**
On your computer, or your own server with Docker. We never receive it. What you send to the assistant goes to the
AI provider you chose, so pick one you trust. If someone else gave you the AI key, your requests go through their
account with that provider.

**How do I update?**
The app tells you when a new version is out. Your data is backed up before the update and stays where it is.

**How do I back up or move to another computer?**
**Settings › Backup and restore › Download a backup**, then choose **Restore from a backup** when you set up the
new install.

---

> **Creator note:** Writing here is always the hardest thing. Enjoy Morgana!

<sub>Source-available under the [Functional Source License](LICENSE.md) · [Terms of Use](frontend/src/legal/TERMS.md) · [Contributing](CONTRIBUTING.md)</sub>
