"""telegram reminders

Revision ID: 0003
Revises: 0002
Create Date: 2026-07-15

"""
from alembic import op
import sqlalchemy as sa


revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column("telegram_chat_id", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("telegram_link_code", sa.String(64), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("telegram_link_code_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column(
            "notifications_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "timezone",
            sa.String(64),
            nullable=False,
            server_default=sa.text("'UTC'"),
        ),
    )
    op.create_index("ix_users_telegram_link_code", "users", ["telegram_link_code"], unique=True)

    op.add_column(
        "notes",
        sa.Column("reminder_sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "notes",
        sa.Column(
            "reminder_attempts",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "notes",
        sa.Column("reminder_last_attempt_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_notes_reminder_sent_at", "notes", ["reminder_sent_at"])


def downgrade():
    op.drop_index("ix_notes_reminder_sent_at", "notes")
    op.drop_column("notes", "reminder_last_attempt_at")
    op.drop_column("notes", "reminder_attempts")
    op.drop_column("notes", "reminder_sent_at")

    op.drop_index("ix_users_telegram_link_code", "users")
    op.drop_column("users", "timezone")
    op.drop_column("users", "notifications_enabled")
    op.drop_column("users", "telegram_link_code_expires_at")
    op.drop_column("users", "telegram_link_code")
    op.drop_column("users", "telegram_chat_id")