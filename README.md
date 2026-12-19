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
*"How much did I spend on food this month?"* Free · runs on your computer · your data stays with you.

</div>

<p align="center"><img alt="Asking Morgana when some clothes were bought: it answers with the shops and dates, then the dashboard shows the month's spending" src="docs/images/morgana-chat.gif" width="760"></p>

## Install

### Mac (Apple silicon, macOS 14+)

1. Download `Morgana_<version>_aarch64.dmg`, open it, agree to the license and drag Morgana to **Applications**.
2. Morgana isn't signed by Apple yet, so macOS calls it "damaged" the first time. Open **Terminal** once and run:
   ```sh
   xattr -dr com.apple.quarantine /Applications/Morgana.app
   ```
3. Open Morgana.

> [!NOTE]
> Intel Macs aren't supported by the app yet. Use Docker below for now.

### Windows 10 and 11 (64-bit)

1. Download `Morgana_<version>_x64-setup.exe` and run it.
2. If "Windows protected your PC" appears, click **More info › Run anyway**.
3. Open Morgana from the Start menu.

### Docker (Linux, Intel Macs, servers)

You need [Docker](https://docs.docker.com/get-docker/) with Compose.

```sh
git clone https://github.com/geralm/morgana.git && cd morgana
docker compose up --build -d
```

Then open **<http://localhost:8080>**.

> [!TIP]
> Update: `git pull && docker compose up --build -d`. Stop: `docker compose down` (your data stays).
> Never run `docker compose down -v`: it deletes your data. To use Morgana from your phone, put it behind HTTPS,
> for example with `tailscale serve --bg 8080`.

The first screen walks you through setup: your email and password, your currency, and your AI provider key.

## FAQ

**Why Morgana?**
Keeping receipts is painful: paper piles up, photos get lost in WhatsApp, and spreadsheets take too much time.
Send Morgana a photo, a PDF or a voice note, and ask in plain words: *"How much did I spend on food this month?"*

**Is it free?**
Yes, Morgana is free, with no payments or subscriptions. You connect your own AI provider (OpenAI, Anthropic or a
model you run yourself), and that provider charges you directly for what you use.

**Where is my data?**
On your computer, or your own server with Docker. We never receive it. What you send to the assistant goes to the
AI provider you chose, so pick one you trust.

**How do I update?**
The app tells you when a new version is out. Your data is backed up before the update and stays where it is.

**How do I back up or move to another computer?**
**Settings › Backup and restore › Download a backup**, then choose **Restore from a backup** when you set up the
new install.

---

> **Creator note:** Writing here is always the hardest thing. Enjoy Morgana!

<sub>Source-available under the [Functional Source License](LICENSE.md) · [Terms of Use](frontend/src/legal/TERMS.md) · [Contributing](CONTRIBUTING.md) · Docs for developers: [`docs/`](docs/engineering/README.md) and [`AGENTS.md`](AGENTS.md)</sub>
