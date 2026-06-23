"""Internal, secret-guarded endpoint driven by the external `scheduler` service.

The backend stays HTTP-only: it owns no clock and runs no background thread. The
`scheduler` container POSTs `/internal/tick` once a minute; each tick (1) processes
Telegram `/start` links and (2) dispatches due reminders. All ORM access lives here,
per the "routers own the ORM" rule; network I/O is delegated to `app.telegram`.
"""

import logging
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from .. import telegram
from ..config import settings
from ..deps import get_db
from ..models import Note, TelegramState, User
from ..schemas import TickOut

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/internal", tags=["internal"])


def require_internal_token(x_internal_token: str | None = Header(default=None)) -> None:
    expected = settings.internal_token
    if not expected or x_internal_token != expected:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Forbidden")


def build_reminder_text(note: Note) -> str:
    """Render the reminder message for a note. Pure (no I/O) so it is unit-testable."""
    lines = [f"🔔 Reminder: {note.title}"]
    if note.note_date is not None:
        lines.append(f"📅 {note.note_date.isoformat()}")
    snippet = (note.content or "").strip()
    if snippet:
        if len(snippet) > 200:
            snippet = snippet[:200].rstrip() + "…"
        lines += ["", snippet]
    return "\n".join(lines)


def _get_state(db: Session) -> TelegramState:
    state = db.get(TelegramState, 1)
    if state is None:
        state = TelegramState(id=1, update_offset=0)
        db.add(state)
        db.commit()
        db.refresh(state)
    return state


def _process_telegram_updates(db: Session) -> int:
    """Bind chat_ids from `/start <code>` messages. Returns how many accounts were linked."""
    if not telegram.is_configured():
        return 0
    state = _get_state(db)
    try:
        updates = telegram.get_updates(state.update_offset)
    except Exception:
        logger.exception("getUpdates failed; will retry next tick")
        return 0

    linked = 0
    max_offset = state.update_offset
    for upd in updates:
        update_id = upd.get("update_id")
        if update_id is not None:
            max_offset = max(max_offset, update_id + 1)
        message = upd.get("message") or {}
        text = (message.get("text") or "").strip()
        chat_id = (message.get("chat") or {}).get("id")
        if chat_id is None or not text.startswith("/start"):
            continue
        parts = text.split(maxsplit=1)
        if len(parts) < 2:
            continue
        code = parts[1].strip()
        user = db.query(User).filter(User.telegram_connect_code == code).one_or_none()
        if user is None:
            continue
        user.telegram_chat_id = str(chat_id)
        user.telegram_connect_code = None
        linked += 1
        try:
            telegram.send_message(
                str(chat_id), "✅ Telegram linked. You'll get note reminders here."
            )
        except Exception:
            logger.exception("link confirmation failed for user %s", user.id)

    state.update_offset = max_offset
    db.commit()
    return linked


def _is_due(note_date: date, now_local: datetime) -> bool:
    """A note is due once its date has arrived: a past date, or today at/after REMINDER_HOUR."""
    if note_date < now_local.date():
        return True
    if note_date == now_local.date():
        return now_local.hour >= settings.reminder_hour
    return False


def _user_now(user: User) -> datetime:
    """Current time in the user's timezone (falls back to global REMINDER_TZ, then UTC)."""
    tz_name = user.timezone or settings.reminder_tz
    try:
        return datetime.now(ZoneInfo(tz_name))
    except Exception:
        logger.warning("Unknown timezone %r for user %s; using UTC", tz_name, user.id)
        return datetime.now(UTC)


def _dispatch_due_reminders(db: Session) -> int:
    """Send reminders for due, opted-in notes. Returns how many were sent this tick."""
    # Pre-filter generously in SQL: a note can be "today" up to a day ahead of the UTC date
    # for far-east timezones. The exact, per-user-timezone check happens in Python below.
    upper_bound = datetime.now(UTC).date() + timedelta(days=1)
    candidates = (
        db.query(Note, User)
        .join(User, Note.user_id == User.id)
        .filter(
            User.telegram_chat_id.is_not(None),
            User.notifications_enabled.is_(True),
            Note.remind.is_(True),
            Note.reminder_sent_at.is_(None),
            Note.archived_at.is_(None),
            Note.note_date.is_not(None),
            Note.note_date <= upper_bound,
        )
        .all()
    )

    sent = 0
    for note, user in candidates:
        if not _is_due(note.note_date, _user_now(user)):
            continue
        try:
            ok = telegram.send_message(user.telegram_chat_id, build_reminder_text(note))
        except Exception:
            # Transient failure (network / 429 / 5xx): leave reminder_sent_at unset so the
            # next tick retries. Nothing is marked, so nothing double-sends.
            logger.exception("reminder send failed for note %s; will retry", note.id)
            continue
        if ok:
            note.reminder_sent_at = datetime.now(UTC)
            sent += 1
    db.commit()
    return sent


@router.post("/tick", response_model=TickOut, dependencies=[Depends(require_internal_token)])
def tick(db: Session = Depends(get_db)) -> TickOut:
    linked = _process_telegram_updates(db)
    reminders_sent = _dispatch_due_reminders(db)
    return TickOut(linked=linked, reminders_sent=reminders_sent)
