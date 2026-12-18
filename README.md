<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/morgana-logo-dark.svg">
  <img alt="Morgana" src="docs/images/morgana-logo-light.svg" width="360">
</picture>
<br></br>

**The problem**: Your receipts are all on paper. You'd like them digital, but spreadsheets like Excel take too much work, and you still can't easily see where your money goes.

**The solution**: Morgana turns the receipts, invoices and voice notes you already have into clear, trustworthy records you can question through a simple chat.

Self-hosted · single owner · your data stays on your machine

</div>

## Install the desktop app

No Docker needed. Download the latest installer from **[Releases](https://github.com/geralm/morgana/releases)**:

| Your computer | File |
| --- | --- |
| Mac with Apple silicon (M1 or later), macOS 14+ | `Morgana_<version>_aarch64.dmg` |
| Windows 10/11, 64-bit | `Morgana_<version>_x64-setup.exe` |

Check the file against `SHA256SUMS` from the same release if you like (`shasum -a 256 <file>` on a Mac, `certutil -hashfile <file> SHA256` on Windows).

The betas are **not signed yet**, so your computer asks once before opening them:

- **Mac:** open the .dmg, agree to the license and drag Morgana to Applications. Until Morgana is signed by Apple, macOS says it "is damaged" when you first open it, with no way to open it anyway. Open **Terminal** once and run:

  ```sh
  xattr -dr com.apple.quarantine /Applications/Morgana.app
  ```

  It removes the "downloaded from the internet" mark from Morgana only; then open Morgana as usual.
- **Windows:** run the installer. If "Windows protected your PC" appears, click **More info › Run anyway**. It installs for your user only, so no administrator is needed.

Morgana runs on your computer only (desktop only for now, no phone access). Your data stays in your user folder and survives updates and reinstalls. To use Morgana from your phone, install it on a server with Docker instead.

---

## Install on a server (Docker)

You only need **Docker** with Compose v2.

**1 · Get the code**

```sh
git clone https://github.com/geralm/morgana.git morgana
cd morgana
```

<sub>The repository is private: sign in to GitHub when asked (with a [token](https://github.com/settings/tokens) as the password), or run `gh auth login` first.</sub>

**2 · Start it**

```sh
docker compose up --build -d
```

**3 · Open it**

Go to **<http://localhost:8080>** and follow the setup screen:

- enter your email and choose a password: you log in with them;
- set your currency;
- add an AI provider key, now or later in Settings.

Already have a backup? Choose **Restore from a backup** on that screen instead.

---

## Everyday

| | |
| --- | --- |
| Stop | `docker compose down` (your data stays) |
| Update | `git pull && docker compose up --build -d` |
| Back up | **Settings › Backup and restore › Download a backup** |
| Move to another machine | Install there, then **Restore from a backup** at setup |

**Forgot your password?** On the server, set your email and a new password; every device is logged out:

```sh
docker compose stop backend
docker compose run --rm backend python -m app.devtools set-login
docker compose start backend
```

> [!WARNING]
> Never run `docker compose down -v` or `docker volume rm`: they delete all your data.

> [!NOTE]
> Morgana serves plain HTTP. Beyond `localhost`, put it behind HTTPS: [Tailscale](#private-https-with-tailscale) below, or a reverse proxy (Caddy, Traefik, nginx).

---

## Private HTTPS with Tailscale

Reach Morgana from your phone or laptop at a private `https://…ts.net` address, with no ports opened to the internet.

**1 · Once, in the [Tailscale admin console](https://login.tailscale.com/admin/dns):** enable **MagicDNS** and **HTTPS Certificates**.

**2 · On the machine running Morgana:**

```sh
tailscale serve --bg 8080
```

If Tailscale runs in a container with `network_mode: host`, prefix the command with `docker exec <tailscale-container>`.

**3 · Open** the address it prints, e.g. `https://<machine>.<tailnet>.ts.net`, from any device on your tailnet.

**Optional · close plain HTTP.** In `docker-compose.yml`, set the frontend's port to `"127.0.0.1:8080:8080"`, then run `docker compose up -d`. Morgana then answers only through Tailscale and on the machine itself.

<sub>Use `serve`, not `funnel`: funnel makes the app public. To turn it off: `tailscale serve --https=443 off`.</sub>

---

## Architecture

Where Morgana is heading: the target of the port now under way. Details and phases: [`docs/engineering/architecture.md`](docs/engineering/architecture.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/target-architecture-dark.svg">
  <img alt="Target architecture: web app, API, ledger, ingestion worker, agent, query engine, LLM gateway, sandbox runner, over a platform of database, object storage and outbox" src="docs/images/target-architecture.svg" width="760">
</picture>

## License and terms

Morgana is **source-available**, not open source: you may download it, run it for yourself or your organization,
read the code and change it. You may not sell it, offer it as a competing product or service, or use the Morgana name
and logo for your own version.

| File | What it covers |
|---|---|
| [`LICENSE.md`](LICENSE.md) | Functional Source License 1.1 (FSL-1.1-ALv2); each version also becomes Apache 2.0 two years after release |
| [`TRADEMARKS.md`](docs/TRADEMARKS.md) | The Morgana name, logo and look |
| [Terms of Use](frontend/src/legal/TERMS.md) | Your data, AI providers, feedback, no advice, no warranty. Creating an account accepts them |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | How to contribute, and the contribution agreement |
| [`THIRD-PARTY-NOTICES.md`](docs/THIRD-PARTY-NOTICES.md) | The open-source packages Morgana uses, with their licenses |

---

<sub>Product spec: [`docs/spec/`](docs/spec/README.md) · Engineering docs: [`docs/engineering/`](docs/engineering/README.md) · Contributors and coding agents: [`AGENTS.md`](AGENTS.md)</sub>
