<div align="center">

# Morgana

**Turns the receipts, invoices and voice notes you already have into clear, trustworthy records you can question.**

Self-hosted · single owner · your data stays on your machine

</div>

---

## Install

You only need **Docker** with Compose v2.

**1 · Get the code**

```sh
git clone https://github.com/geralm/jp-morgana.git morgana
cd morgana
```

<sub>The repository is private: sign in to GitHub when asked (with a [token](https://github.com/settings/tokens) as the password), or run `gh auth login` first.</sub>

**2 · Start it**

```sh
docker compose up --build -d
```

**3 · Open it**

Go to **<http://localhost:8080>** and follow the setup screen:

- choose a password;
- pick where records are kept (CSV or SQLite; it can't be changed later);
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

> [!WARNING]
> Never run `docker compose down -v` or `docker volume rm`: they delete all your data.
> Backups hold your data unencrypted and leave out API keys. Keep them somewhere safe.

> [!NOTE]
> Morgana serves plain HTTP. Beyond `localhost`, put it behind an HTTPS reverse proxy (Caddy, Traefik, nginx) or a VPN.

---

<sub>Product spec: [`docs/spec/`](docs/spec/README.md) · Contributors and coding agents: [`AGENTS.md`](AGENTS.md)</sub>
