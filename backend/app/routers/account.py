import secrets
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..auth import hash_password, verify_password
from ..deps import get_bot_username, get_current_user, get_db
from ..models import User
from ..rate_limit import (
    auth_rate_limit_key,
    check_auth_rate_limit,
    clear_auth_failures,
    record_auth_failure,
)
from ..schemas import (
    AccountSettingsOut,
    AccountSettingsPatch,
    ChangePasswordIn,
    DeleteAccountIn,
    OkOut,
    TelegramLinkCodeOut,
)

router = APIRouter(prefix="/account", tags=["account"])


@router.post("/change-password", response_model=OkOut)
def change_password(
    request: Request,
    payload: ChangePasswordIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OkOut:
    rate_limit_key = auth_rate_limit_key(request, "change-password", user.id)
    check_auth_rate_limit(rate_limit_key)
    if not verify_password(payload.current_password, user.password_hash):
        record_auth_failure(rate_limit_key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Current password is wrong")
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    clear_auth_failures(rate_limit_key)
    return OkOut()


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    request: Request,
    payload: DeleteAccountIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    rate_limit_key = auth_rate_limit_key(request, "delete-account", user.id)
    check_auth_rate_limit(rate_limit_key)
    if not verify_password(payload.password, user.password_hash):
        record_auth_failure(rate_limit_key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Password is wrong")
    db.delete(user)
    db.commit()
    clear_auth_failures(rate_limit_key)


@router.get("/settings", response_model=AccountSettingsOut)
def get_settings(
    user: User = Depends(get_current_user),
    bot_username: str | None = Depends(get_bot_username),
) -> AccountSettingsOut:
    return AccountSettingsOut(
        telegram_linked=user.telegram_chat_id is not None,
        notifications_enabled=user.notifications_enabled,
        timezone=user.timezone,
        bot_username=bot_username,
    )


@router.patch("/settings", response_model=AccountSettingsOut)
def patch_settings(
    payload: AccountSettingsPatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    bot_username: str | None = Depends(get_bot_username),
) -> AccountSettingsOut:
    if payload.timezone is not None:
        try:
            ZoneInfo(payload.timezone)
        except (KeyError, TypeError, ValueError):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid timezone") from None

    if payload.notifications_enabled is not None:
        user.notifications_enabled = payload.notifications_enabled
    if payload.timezone is not None:
        user.timezone = payload.timezone
    db.commit()

    return AccountSettingsOut(
        telegram_linked=user.telegram_chat_id is not None,
        notifications_enabled=user.notifications_enabled,
        timezone=user.timezone,
        bot_username=bot_username,
    )


@router.post("/telegram/link-code", response_model=TelegramLinkCodeOut)
def create_link_code(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    bot_username: str | None = Depends(get_bot_username),
) -> TelegramLinkCodeOut:
    if bot_username is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Telegram bot is not configured")

    code = secrets.token_urlsafe(16)
    expires_at = datetime.now(UTC) + timedelta(minutes=10)
    user.telegram_link_code = code
    user.telegram_link_code_expires_at = expires_at
    db.commit()

    return TelegramLinkCodeOut(
        code=code,
        deep_link=f"https://t.me/{bot_username}?start={code}",
        expires_at=expires_at,
    )


@router.delete("/telegram", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_telegram(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    user.telegram_chat_id = None
    user.notifications_enabled = False
    user.telegram_link_code = None
    user.telegram_link_code_expires_at = None
    db.commit()
