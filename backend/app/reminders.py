"""Pure, testable reminder logic — no I/O, no settings access."""

from contextlib import suppress
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy import update as sql_update

from .models import Note, User


def find_due_notes(db, now: datetime, max_attempts: int) -> list[Note]:
    rows = (
        db.execute(
            select(Note)
            .join(User, Note.user_id == User.id)
            .where(
                Note.reminder_sent_at.is_(None),
                Note.archived_at.is_(None),
                Note.note_date.isnot(None),
                Note.reminder_attempts < max_attempts,
                User.notifications_enabled == True,  # noqa: E712
                User.telegram_chat_id.isnot(None),
            )
        )
        .scalars()
        .all()
    )

    due: list[Note] = []
    for note in rows:
        user = note.owner
        # Fallback to UTC on invalid timezone — one bad row must not crash the loop.
        try:
            tz = ZoneInfo(user.timezone)
        except (KeyError, TypeError, ValueError):
            tz = ZoneInfo("UTC")

        local_date = now.astimezone(tz).date()
        if note.note_date > local_date:
            continue

        # Exponential backoff (SQLite returns naive datetimes — treat as UTC).
        if note.reminder_last_attempt_at is not None:
            last_attempt = note.reminder_last_attempt_at
            if last_attempt.tzinfo is None:
                last_attempt = last_attempt.replace(tzinfo=UTC)
            backoff = timedelta(minutes=2**note.reminder_attempts)
            if now < last_attempt + backoff:
                continue

        due.append(note)

    return due


def claim_note(db, note_id: int, now: datetime) -> bool:
    result = db.execute(
        sql_update(Note)
        .where(Note.id == note_id, Note.reminder_sent_at.is_(None))
        .values(reminder_sent_at=now)
    )
    db.commit()
    return result.rowcount == 1


def build_reminder_text(note: Note) -> str:
    return f"Reminder: {note.title} {note.note_date.isoformat()}"


def process_due_reminders(db, tg, now: datetime, max_attempts: int) -> int:
    sent = 0
    for note in find_due_notes(db, now, max_attempts):
        if not claim_note(db, note.id, now):
            continue  # claimed by another worker

        user = note.owner
        try:
            tg.send_message(user.telegram_chat_id, build_reminder_text(note))
            sent += 1
        except Exception:
            # Rollback claim + increment attempts for later retry.
            db.execute(
                sql_update(Note)
                .where(Note.id == note.id)
                .values(
                    reminder_sent_at=None,
                    reminder_attempts=Note.reminder_attempts + 1,
                    reminder_last_attempt_at=now,
                )
            )
            db.commit()

    return sent


def process_telegram_updates(db, tg, offset: int, now: datetime) -> int:
    updates = tg.get_updates(offset=offset)
    new_offset = offset

    for update in updates:
        update_id = update.get("update_id", 0)
        new_offset = max(new_offset, update_id + 1)

        message = update.get("message")
        if not message:
            continue

        text = (message.get("text") or "").strip()
        chat_id = message.get("chat", {}).get("id")
        if not chat_id or not text.startswith("/start "):
            continue

        code = text[len("/start ") :].strip()
        if not code:
            continue

        user = db.execute(
            select(User).where(
                User.telegram_link_code == code,
                User.telegram_link_code_expires_at.isnot(None),
                User.telegram_link_code_expires_at > now,
            )
        ).scalar_one_or_none()

        if user is None:
            continue

        user.telegram_chat_id = chat_id
        user.telegram_link_code = None
        user.telegram_link_code_expires_at = None
        db.commit()

        with suppress(Exception):
            tg.send_message(chat_id, "Linked! You will receive reminders here.")

    return new_offset
