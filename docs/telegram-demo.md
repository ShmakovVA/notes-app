# Telegram reminders — demo

End-to-end proof that a note reminder reaches Telegram. Takes ~3 minutes.

## 0. Create a bot

In Telegram, talk to **@BotFather** → `/newbot` → note the **token**. (The bot's username is
resolved automatically from the token via `getMe`.)

## 1. Configure & start

Set the bot token (everything else has working defaults), then bring the stack up:

```bash
export TELEGRAM_BOT_TOKEN="123456:ABC..."   # from BotFather
export INTERNAL_TOKEN="dev-internal-token-change-me"
# Optional: send at 09:00 in your timezone instead of UTC
# export REMINDER_TZ="Europe/Amsterdam"
# export REMINDER_HOUR=9

make up
make seed   # demo user: demo / demo1234 (its dated notes already have remind=on)
```

Without `TELEGRAM_BOT_TOKEN` the app still boots and `make up`/`make seed` work — the
reminder feature is simply inert.

## 2. Link Telegram

1. Open http://localhost:5173, log in as `demo` / `demo1234`.
2. **Settings → Telegram reminders → Connect Telegram.** A `t.me/<bot>?start=<code>` link
   opens; press **Start** in Telegram.
3. The `scheduler` polls `getUpdates` every 60s. Within a minute the bot replies
   "✅ Telegram linked"; the Settings status flips to **connected**. (Click *Refresh status*
   to check immediately.)

To force it without waiting for the minute tick:

```bash
curl -fsS -X POST -H "X-Internal-Token: $INTERNAL_TOKEN" \
  http://localhost:8000/api/internal/tick
# -> {"linked":1,"reminders_sent":0}
```

## 3. Trigger a reminder

The seeded "Grocery list" note is dated **today** with the reminder on, so once linked it
fires on the next due tick (today, at/after `REMINDER_HOUR`). Or create your own note with
today's date and the **🔔 Remind in Telegram** box checked.

Force a tick and watch the message arrive in Telegram:

```bash
curl -fsS -X POST -H "X-Internal-Token: $INTERNAL_TOKEN" \
  http://localhost:8000/api/internal/tick
# -> {"linked":0,"reminders_sent":1}
```

## 4. Prove idempotency (no double-send)

Run the same tick again — the note is already stamped `reminder_sent_at`, so nothing resends:

```bash
curl -fsS -X POST -H "X-Internal-Token: $INTERNAL_TOKEN" \
  http://localhost:8000/api/internal/tick
# -> {"linked":0,"reminders_sent":0}
```

## 5. Negatives

```bash
# Wrong / missing secret is rejected:
curl -s -o /dev/null -w "%{http_code}\n" -X POST \
  http://localhost:8000/api/internal/tick           # -> 403
```

Toggling **Send reminders** off in Settings, unchecking a note's reminder, or archiving it
all stop future sends.
