# Finance Assistant

A self-hosted, single-owner personal finance assistant. You send receipts, invoices, PDFs, text and voice notes. The app turns them into financial records you can question in a chat and a dashboard.

The product and architecture are specified in [`docs/spec/`](docs/spec/README.md). Coding agents start with [`AGENTS.md`](AGENTS.md).

## Run it

You need Docker with Docker Compose v2.

```sh
docker compose up --build -d     # build and start backend and frontend
docker compose ps                # both services should be "running" / "healthy"
```

Open <http://localhost:8080>. Only the frontend port (8080) is published. The frontend serves the web app and forwards `/api` to the backend, which is not reachable from the host.

Stop it with `docker compose down`. Your data stays in the volumes.

On first visit the app shows the setup screen: owner password, where records are kept (CSV, the default, or SQLite, recommended), home currency and time zone. The storage choice is fixed after setup.

The backend runs exactly one worker process. Do not add `--workers`: a second worker is refused and only logs `startup_refused` with `"code": "single_worker"`.

## Where your data lives

| Volume | Mounted at (backend) | Holds |
| --- | --- | --- |
| `data` | `/app/data` | Records (CSV or SQLite), settings, `instance.json` (the storage choice), the encrypted secrets (`secrets.enc`) and the instance key (`secret.key`) |
| `files` | `/app/files` | Original documents, audio and exports (local storage) |

Both folders belong to the backend's `app` user, mode `0700`. Back them up with the stack stopped, for example:

```sh
docker compose down
docker run --rm -v <project>_data:/v -v "$PWD":/backup alpine tar czf /backup/data.tgz -C /v .
```

Keep `secret.key` with the rest of `data`: without it, the stored API keys and documents cannot be decrypted.

`<project>` is the Compose project name (by default, this folder's name). `docker volume ls` shows the exact volume names.

**Never run `docker compose down -v` or `docker volume rm` on these volumes unless you mean to delete all your data.**

## HTTPS is your responsibility

The app serves plain HTTP on port 8080 (AD-18). If you reach it from anything other than `localhost`, put it behind a reverse proxy that terminates HTTPS (for example Caddy, Traefik or nginx with a certificate), or use a private network such as a VPN.

Without HTTPS:

- Your password and session cookie travel unencrypted.
- The browser blocks voice recording; the app offers audio upload instead (A23).

## Object storage (MinIO)

Optional MinIO storage is planned as a Compose profile, but it is not available yet. Local storage in the `files` volume is the default.

## Development

- Backend: Python 3.11, FastAPI, dependencies locked with [uv](https://docs.astral.sh/uv/) (`backend/pyproject.toml`, `backend/uv.lock`).
- Frontend: Vite + React + TypeScript with pnpm (`frontend/package.json`, `frontend/pnpm-lock.yaml`). `pnpm dev` serves the app on port 5173 and forwards `/api` to a backend on `localhost:8000`.
