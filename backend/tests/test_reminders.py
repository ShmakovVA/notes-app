"""Tests for the pure reminder logic using FakeTelegram and an in-memory SQLite db."""

from datetime import UTC, date, datetime, timedelta

from app.models import Note, User
from app.reminders import (
    build_reminder_text,
    claim_note,
    find_due_notes,
    process_due_reminders,
    process_telegram_updates,
)


class FakeTelegram:
    def __init__(self, updates=None, raise_on_send=False):
        self.sent = []
        self.updates = updates or []
        self.raise_on_send = raise_on_send

    def send_message(self, chat_id, text):
        if self.raise_on_send:
            raise RuntimeError("simulated send failure")
        self.sent.append((chat_id, text))

    def get_updates(self, offset=None, timeout=0):
        return self.updates


def dt(y, m, d, **kw):
    return datetime(y, m, d, tzinfo=UTC, **kw)


def make_user(db, **overrides):
    attrs = dict(
        username="u",
        password_hash="h",
        telegram_chat_id=12345,
        notifications_enabled=True,
        timezone="UTC",
    )
    attrs.update(overrides)
    u = User(**attrs)
    db.add(u)
    db.commit()
    return u


def make_note(db, user, **overrides):
    attrs = dict(
        user_id=user.id,
        title="Test Note",
        content="",
        note_date=date.today(),
        tags=[],
        reminder_attempts=0,
    )
    attrs.update(overrides)
    n = Note(**attrs)
    db.add(n)
    db.commit()
    return n


class TestFindDueNotes:
    def test_returns_due_note(self, db_session):
        u = make_user(db_session)
        n = make_note(db_session, u)
        due = find_due_notes(db_session, dt(2026, 7, 15), max_attempts=5)
        assert n in due

    def test_excludes_archived(self, db_session):
        u = make_user(db_session)
        n = make_note(db_session, u, archived_at=dt(2026, 7, 10))
        due = find_due_notes(db_session, dt(2026, 7, 15), max_attempts=5)
        assert n not in due

    def test_excludes_notifications_disabled(self, db_session):
        u = make_user(db_session, notifications_enabled=False)
        n = make_note(db_session, u)
        due = find_due_notes(db_session, dt(2026, 7, 15), max_attempts=5)
        assert n not in due

    def test_excludes_no_chat_id(self, db_session):
        u = make_user(db_session, telegram_chat_id=None)
        n = make_note(db_session, u)
        due = find_due_notes(db_session, dt(2026, 7, 15), max_attempts=5)
        assert n not in due

    def test_excludes_already_sent(self, db_session):
        u = make_user(db_session)
        n = make_note(db_session, u, reminder_sent_at=dt(2026, 7, 14))
        due = find_due_notes(db_session, dt(2026, 7, 15), max_attempts=5)
        assert n not in due

    def test_excludes_no_note_date(self, db_session):
        u = make_user(db_session)
        n = make_note(db_session, u, note_date=None)
        due = find_due_notes(db_session, dt(2026, 7, 15), max_attempts=5)
        assert n not in due

    def test_excludes_max_attempts_exceeded(self, db_session):
        u = make_user(db_session)
        n = make_note(db_session, u, reminder_attempts=5)
        due = find_due_notes(db_session, dt(2026, 7, 15), max_attempts=5)
        assert n not in due

    def test_timezone_tokyo_starts_today(self, db_session):
        u = make_user(db_session, timezone="Asia/Tokyo")
        n = make_note(db_session, u, note_date=date(2026, 7, 15))
        now_utc = dt(2026, 7, 14, hour=15)  # 2026-07-15 00:00 JST
        due = find_due_notes(db_session, now_utc, max_attempts=5)
        assert n in due

    def test_timezone_utc_future_not_due(self, db_session):
        u = make_user(db_session, timezone="UTC")
        n = make_note(db_session, u, note_date=date(2026, 7, 16))
        due = find_due_notes(db_session, dt(2026, 7, 15), max_attempts=5)
        assert n not in due

    def test_backoff_skips_recently_failed(self, db_session):
        u = make_user(db_session)
        now = dt(2026, 7, 15, hour=12)
        n = make_note(
            db_session,
            u,
            reminder_attempts=0,
            reminder_last_attempt_at=now - timedelta(seconds=30),
        )
        due = find_due_notes(db_session, now, max_attempts=5)
        assert n not in due

    def test_backoff_allows_after_delay(self, db_session):
        u = make_user(db_session)
        now = dt(2026, 7, 15, hour=12)
        n = make_note(
            db_session,
            u,
            reminder_attempts=0,
            reminder_last_attempt_at=now - timedelta(minutes=2),
        )
        due = find_due_notes(db_session, now, max_attempts=5)
        assert n in due

    def test_invalid_timezone_falls_back_to_utc(self, db_session):
        u = make_user(db_session, timezone="NOT_A_TZ")
        n = make_note(db_session, u, note_date=date(2026, 7, 15))
        due = find_due_notes(db_session, dt(2026, 7, 15), max_attempts=5)
        assert n in due

    def test_past_date_still_due(self, db_session):
        u = make_user(db_session)
        n = make_note(db_session, u, note_date=date(2026, 7, 10))
        due = find_due_notes(db_session, dt(2026, 7, 15), max_attempts=5)
        assert n in due


class TestClaimNote:
    def test_first_claim_succeeds(self, db_session):
        u = make_user(db_session)
        n = make_note(db_session, u)
        assert claim_note(db_session, n.id, dt(2026, 7, 15)) is True

    def test_second_claim_fails(self, db_session):
        u = make_user(db_session)
        n = make_note(db_session, u)
        assert claim_note(db_session, n.id, dt(2026, 7, 15)) is True
        assert claim_note(db_session, n.id, dt(2026, 7, 15)) is False


class TestBuildReminderText:
    def test_contains_title_and_date(self, db_session):
        u = make_user(db_session)
        n = make_note(db_session, u, title="Meeting", note_date=date(2026, 7, 15))
        text = build_reminder_text(n)
        assert "Meeting" in text
        assert "2026-07-15" in text


class TestProcessDueReminders:
    def test_sends_once(self, db_session):
        u = make_user(db_session)
        make_note(db_session, u)
        tg = FakeTelegram()
        now = dt(2026, 7, 15)

        sent1 = process_due_reminders(db_session, tg, now, max_attempts=5)
        sent2 = process_due_reminders(db_session, tg, now, max_attempts=5)

        assert sent1 == 1
        assert sent2 == 0
        assert len(tg.sent) == 1

    def test_send_failure_rolls_back_claim(self, db_session):
        u = make_user(db_session)
        n = make_note(db_session, u)
        tg = FakeTelegram(raise_on_send=True)
        now = dt(2026, 7, 15)

        sent = process_due_reminders(db_session, tg, now, max_attempts=5)
        assert sent == 0

        db_session.refresh(n)
        assert n.reminder_sent_at is None
        assert n.reminder_attempts == 1
        # SQLite returns naive datetime — compare the UTC epoch.
        last = n.reminder_last_attempt_at
        if last is not None and last.tzinfo is None:
            last = last.replace(tzinfo=UTC)
        assert last == now

    def test_backoff_after_failure(self, db_session):
        u = make_user(db_session)
        make_note(db_session, u)
        tg = FakeTelegram(raise_on_send=True)
        now = dt(2026, 7, 15)

        process_due_reminders(db_session, tg, now, max_attempts=5)
        sent2 = process_due_reminders(db_session, tg, now, max_attempts=5)
        assert sent2 == 0

    def test_exhausted_attempts_exclude_note(self, db_session):
        u = make_user(db_session)
        n = make_note(db_session, u)
        tg = FakeTelegram(raise_on_send=True)
        now = dt(2026, 7, 15)

        for _ in range(5):
            process_due_reminders(db_session, tg, now, max_attempts=5)
            # Advance well past the worst-case backoff (2^4=16 min).
            now += timedelta(minutes=20)

        db_session.refresh(n)
        assert n.reminder_attempts == 5
        due = find_due_notes(db_session, now + timedelta(minutes=10), max_attempts=5)
        assert n not in due


class TestProcessTelegramUpdates:
    def test_link_valid_code(self, db_session):
        u = make_user(
            db_session,
            telegram_chat_id=None,
            telegram_link_code="abc123",
            telegram_link_code_expires_at=dt(2026, 7, 20),
        )
        tg = FakeTelegram(
            updates=[
                {
                    "update_id": 1,
                    "message": {
                        "text": "/start abc123",
                        "chat": {"id": 999},
                    },
                }
            ]
        )
        now = dt(2026, 7, 15)

        new_offset = process_telegram_updates(db_session, tg, offset=0, now=now)
        assert new_offset == 2

        db_session.refresh(u)
        assert u.telegram_chat_id == 999
        assert u.telegram_link_code is None
        assert u.telegram_link_code_expires_at is None
        assert len(tg.sent) == 1
        assert tg.sent[0][0] == 999

    def test_link_expired_code(self, db_session):
        u = make_user(
            db_session,
            telegram_chat_id=None,
            telegram_link_code="expired",
            telegram_link_code_expires_at=dt(2026, 7, 10),
        )
        tg = FakeTelegram(
            updates=[
                {
                    "update_id": 2,
                    "message": {
                        "text": "/start expired",
                        "chat": {"id": 888},
                    },
                }
            ]
        )
        now = dt(2026, 7, 15)

        process_telegram_updates(db_session, tg, offset=0, now=now)
        db_session.refresh(u)
        assert u.telegram_chat_id is None

    def test_link_unknown_code(self, db_session):
        tg = FakeTelegram(
            updates=[
                {
                    "update_id": 3,
                    "message": {
                        "text": "/start unknown",
                        "chat": {"id": 777},
                    },
                }
            ]
        )
        now = dt(2026, 7, 15)
        new_offset = process_telegram_updates(db_session, tg, offset=0, now=now)
        assert new_offset == 4

    def test_offset_advances_correctly(self, db_session):
        tg = FakeTelegram(
            updates=[
                {"update_id": 10, "message": {"text": "/start x", "chat": {"id": 1}}},
                {"update_id": 5, "message": {"text": "/start y", "chat": {"id": 2}}},
                {"update_id": 12, "message": {"text": "foo", "chat": {"id": 3}}},
            ]
        )
        now = dt(2026, 7, 15)
        new_offset = process_telegram_updates(db_session, tg, offset=0, now=now)
        assert new_offset == 13  # max(10,5,12)+1

    def test_ignores_message_without_text(self, db_session):
        tg = FakeTelegram(
            updates=[
                {
                    "update_id": 1,
                    "message": {"chat": {"id": 1}},
                }
            ]
        )
        now = dt(2026, 7, 15)
        new_offset = process_telegram_updates(db_session, tg, offset=0, now=now)
        assert new_offset == 2
