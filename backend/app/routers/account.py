import secrets
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from .. import telegram
from ..auth import hash_password, verify_password
from ..deps import get_current_user, get_db
from ..models import User
from ..rate_limit import (
    auth_rate_limit_key,
    check_auth_rate_limit,
    clear_auth_failures,
    record_auth_failure,
)
from ..schemas import (
    ChangePasswordIn,
    DeleteAccountIn,
    OkOut,
    TelegramConnectOut,
    TelegramSettingsIn,
    TelegramStatusOut,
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


@router.post("/telegram/connect", response_model=TelegramConnectOut)
def telegram_connect(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TelegramConnectOut:
    if not telegram.is_configured():
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Telegram bot is not configured on the server"
        )
    username = telegram.get_bot_username()
    if not username:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Could not resolve the Telegram bot username"
        )
    code = secrets.token_urlsafe(16)
    user.telegram_connect_code = code
    db.commit()
    return TelegramConnectOut(link=f"https://t.me/{username}?start={code}")


def _telegram_status(user: User) -> TelegramStatusOut:
    return TelegramStatusOut(
        linked=user.telegram_chat_id is not None,
        notifications_enabled=user.notifications_enabled,
        timezone=user.timezone,
    )


@router.get("/telegram", response_model=TelegramStatusOut)
def telegram_status(user: User = Depends(get_current_user)) -> TelegramStatusOut:
    return _telegram_status(user)


@router.patch("/telegram", response_model=TelegramStatusOut)
def telegram_settings(
    payload: TelegramSettingsIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TelegramStatusOut:
    # Partial update: only touch fields the client actually sent.
    fields = payload.model_dump(exclude_unset=True)
    if "notifications_enabled" in fields and fields["notifications_enabled"] is not None:
        user.notifications_enabled = fields["notifications_enabled"]
    if "timezone" in fields:
        tz = (fields["timezone"] or "").strip()
        if tz:
            try:
                ZoneInfo(tz)
            except (ZoneInfoNotFoundError, ValueError):
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, f"Unknown timezone: {tz}"
                ) from None
            user.timezone = tz
        else:
            user.timezone = None  # empty clears it -> falls back to global REMINDER_TZ
    db.commit()
    return _telegram_status(user)


@router.delete("/telegram", status_code=status.HTTP_204_NO_CONTENT)
def telegram_unlink(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    user.telegram_chat_id = None
    user.telegram_connect_code = None
    db.commit()
