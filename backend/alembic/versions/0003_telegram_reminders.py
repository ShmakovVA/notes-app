"""telegram reminders

Revision ID: 0003
Revises: 0002
Create Date: 2026-06-23

"""
from alembic import op
import sqlalchemy as sa


revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("telegram_chat_id", sa.String(64), nullable=True))
    op.add_column("users", sa.Column("telegram_connect_code", sa.String(64), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "notifications_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.create_index(
        "ix_users_telegram_connect_code", "users", ["telegram_connect_code"]
    )

    op.add_column(
        "notes",
        sa.Column("remind", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "notes",
        sa.Column("reminder_sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_notes_reminder_sent_at", "notes", ["reminder_sent_at"])

    op.create_table(
        "telegram_state",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("update_offset", sa.BigInteger, nullable=False, server_default="0"),
    )


def downgrade():
    op.drop_table("telegram_state")

    op.drop_index("ix_notes_reminder_sent_at", "notes")
    op.drop_column("notes", "reminder_sent_at")
    op.drop_column("notes", "remind")

    op.drop_index("ix_users_telegram_connect_code", "users")
    op.drop_column("users", "notifications_enabled")
    op.drop_column("users", "telegram_connect_code")
    op.drop_column("users", "telegram_chat_id")
