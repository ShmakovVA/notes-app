"""Background reminder worker. Thin wiring — all logic lives in app.reminders."""

import logging
import signal
import time
from datetime import UTC, datetime

from app.config import settings
from app.db import SessionLocal
from app.reminders import process_due_reminders, process_telegram_updates
from app.telegram import TelegramClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

stop = False


def _handle_signal(signum, frame):
    global stop
    stop = True
    log.info("received signal %s, shutting down…", signum)


signal.signal(signal.SIGTERM, _handle_signal)
signal.signal(signal.SIGINT, _handle_signal)


def main():
    if not settings.telegram_bot_token:
        log.info("Telegram disabled (no token), worker idle")
        while not stop:
            time.sleep(1)
        log.info("worker stopped")
        return

    tg = TelegramClient(settings.telegram_bot_token)
    try:
        me = tg.get_me()
        log.info("bot username: %s", me.get("username", "unknown"))
    except Exception as exc:
        log.warning("could not fetch bot info: %s", exc)

    offset: int = 0

    while not stop:
        now = datetime.now(UTC)
        try:
            db = SessionLocal()
            try:
                offset = process_telegram_updates(db, tg, offset, now)
                process_due_reminders(db, tg, now, settings.reminder_max_attempts)
            finally:
                db.close()
        except Exception as exc:
            log.exception("worker tick failed: %s", exc)

        for _ in range(settings.reminder_poll_seconds):
            if stop:
                break
            time.sleep(1)

    log.info("worker stopped")


if __name__ == "__main__":
    main()
