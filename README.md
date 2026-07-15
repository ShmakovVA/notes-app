# Notes

## Submission

- Fork: https://github.com/valmlord/notes-app (branch: `feature/telegram-reminders`)

A personal Markdown notes app. Keep notes, tag them, search them, and pin some to a date so you can browse them on a calendar.

Each user has their own private space. Every note is a Markdown document with a live preview while editing.

## What's inside

- Log in / register (single-user-per-account — no sharing).
- CRUD for notes with Markdown preview.
- Tags with filtering.
- Full-text search across title and body.
- Optional date on a note + a calendar view.

## Run it

Requirements: Docker with Compose.

```bash
make up          # start db + backend + frontend
make seed        # (optional) create a demo user with a few notes
```

Then open <http://localhost:5173>.

Demo credentials (after `make seed`):

- **username:** `demo`
- **password:** `demo1234`

## Common commands

```bash
make help        # list all targets
make logs        # tail logs
make test        # run backend tests
make down        # stop the stack
make clean       # stop and wipe the database volume
```

## Layout

- `backend/` — FastAPI + SQLAlchemy + Alembic, talks to Postgres.
- `frontend/` — React + Vite.
- `docker-compose.yml` — db + backend + frontend + worker (optional).

## Telegram reminders, sharing & export

Three features added on top of the base scaffold.

### Telegram reminders

Link your Telegram account in Settings → Connect Telegram. The bot sends you a reminder when a note's date is reached. Works with user timezone, exponential backoff on failures, and at-most-once delivery.

**To enable:**

1. Talk to [@BotFather](https://t.me/BotFather) on Telegram, create a bot, copy the token.
2. Put it in the **root** `.env` (next to `docker-compose.yml`):
   ```
   TELEGRAM_BOT_TOKEN=123456:ABC-def-...
   ```
3. If the stack is already running, recreate the affected containers:
   ```bash
   docker compose up -d --force-recreate backend worker
   ```
   (Env vars are baked in at container start — editing `.env` alone is not enough.)
4. Without a token the feature is gracefully disabled: the worker logs `Telegram disabled (no token)` and idles.

**Demo scenario for reviewers:**

```bash
make up && make seed
# open http://localhost:5173, login demo / demo1234
# Settings → Connect Telegram → open the deep-link in Telegram → press Start
# enable notifications → the "Grocery list" note (date=today) will arrive in Telegram.
```

> 🖼 Screenshot / screen recording — https://github.com/user-attachments/assets/d4f51a26-4eca-4f30-89b0-662cea1a11fc

### Sharing

Any note can be shared via a public read-only link. Click 🔗 in the editor toolbar → a link is copied to the clipboard. Open it in an incognito window — no login required. Click again to revoke the link. The public page shows only title, content, tags, and date — no private fields.

### Export

- **Single note:** ⬇ button in the editor → downloads a `.md` file with front-matter (title, date, tags).
- **All notes:** Settings → Export all notes → downloads a `.zip` of all active notes as `.md` files.

## Tooling

Built with a two-model workflow, both driven through Claude Code:

- **Architect — Claude Opus 4.8.** Broke the work into 10 small,
  idempotent milestones, wrote a spec per milestone, and reviewed every diff
  against the scaffold's rules (router boundaries, dialect-agnostic SQL, i18n
  parity, working `downgrade()`, no `openapi.json` drift).
- **Implementer — DeepSeek v4 Flash.** Executed each milestone spec.
- **Human gate.** Each milestone was committed by hand only after passing
  review and `make test` / `make lint`.

**Why this split:** pairing a strong reasoning model (design + review) with a
faster, cheaper model (mechanical implementation), plus a human approving each
commit, keeps every diff small and on-spec — exactly the discipline a
brownfield repo needs: understand the context, don't break what exists, leave
it tidy. The scaffold is a public repo with no secrets, so the implementer's
provider carried no data-sensitivity concern.

## Design decisions

- **Worker as a separate compose service** — the architecture doc declares "backend — HTTP only". A separate `worker` container runs the polling loop (tick ~15s) without touching the HTTP server.
- **Thin httpx client instead of aiogram** — for 3 API calls (sendMessage, getUpdates, getMe) an async framework is overkill. The client is synchronous, testable via `httpx.MockTransport`.
- **At-most-once idempotence** — atomic `UPDATE ... WHERE reminder_sent_at IS NULL` (rowcount=0 → already claimed). No double-sends.
- **Retries** — on Telegram error, the claim is rolled back, attempts incremented, with exponential backoff (2^attempts minutes) and a max attempts cap.
- **Timezones** — stored as IANA names (`users.timezone`). A note is "due" when the owner's local date reaches `note_date`. The UI auto-detects the browser timezone on first connect.
- **Optional token** — no `TELEGRAM_BOT_TOKEN` → worker idles, the feature is off, the stack runs normally.
- **Deep-link pairing** — `t.me/<bot>?start=<code>` + `getUpdates` polling (works locally without a webhook).
- **Sharing** — random `share_token` via `secrets.token_urlsafe`, public GET `/api/public/notes/{token}` without auth, stripped `PublicNoteOut` (no id/user_id). Revoke = null the token. Public page at `/share/:token` without the app header.
- **Export** — front-matter (`---\ntitle:\ndate:\ntags:\n---\n`) + content. Single `.md` via `Response`, all notes via in-memory `zipfile`. The `/notes/export` route is declared **before** `/notes/{id}` (otherwise "export" is parsed as an id).

## Scaffold observations (weak spots)

- **Tag filter loads all notes into Python** (`routers/notes.py` ~L69) — does not scale. Tags stored as JSON array instead of a join table.
- **Rate-limit is in-memory** — resets on restart and doesn't work with multiple instances.
- **JWT in localStorage** — XSS-vulnerable, no refresh token.
- **Full-text search uses ILIKE** — no index (e.g. `pg_trgm`), scans the entire table.
- **`--reload` in compose command** — dev mode baked as the default.
- **bulk-delete deletes notes one by one** in a Python loop.
- **`Note.updated_at` used `onupdate`** — which bumped on metadata operations (pin, archive), reordering the list. Combined with SQLite's second-granularity `CURRENT_TIMESTAMP`, this made `test_pin` flaky (~1/5). Fixed: `updated_at` only changes on content edit.
- **`ruff format` failed out of the box** on `tests/test_auth.py` — fixed in the first commit.

## Next steps (out of scope)

- Webhook instead of polling; outbox table for at-least-once + dedup; configurable reminder time; digest mode; content snapshot for share links; shared rate-limit store (Redis).

## Known caveats (honest)

- **At-most-once:** a crash between `claim` and `send` loses one message (chosen over duplicates).
- **Polling lag:** up to `reminder_poll_seconds` (15s) delay.
- **getUpdates vs webhook:** they conflict — can't use both simultaneously.
- **Share link shows live content:** no snapshot, the content is queried live.
- **Noisy worker logs:** `httpx` logs every `getUpdates` poll at INFO level. Can be silenced by adjusting the httpx logger level.
- **Dev:** the backend container must be recreated after adding the token to `.env` — editing the file alone is not sufficient.
