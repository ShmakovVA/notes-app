from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6, max_length=128)


class UserOut(BaseModel):
    id: int
    username: str
    model_config = ConfigDict(from_attributes=True)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class NoteIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = ""
    tags: list[str] = []
    note_date: date | None = None


class NoteOut(BaseModel):
    id: int
    title: str
    content: str
    tags: list[str]
    note_date: date | None
    archived_at: datetime | None
    pinned_at: datetime | None
    share_token: str | None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class NotesPage(BaseModel):
    items: list[NoteOut]
    total: int
    limit: int
    offset: int


class CalendarDay(BaseModel):
    date: date
    note_ids: list[int]


class BulkDeleteIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6, max_length=128)


class DeleteAccountIn(BaseModel):
    password: str


class OkOut(BaseModel):
    ok: bool = True


class AccountSettingsOut(BaseModel):
    telegram_linked: bool
    notifications_enabled: bool
    timezone: str
    bot_username: str | None

    model_config = ConfigDict(from_attributes=True)


class AccountSettingsPatch(BaseModel):
    notifications_enabled: bool | None = None
    timezone: str | None = None


class TelegramLinkCodeOut(BaseModel):
    code: str
    deep_link: str
    expires_at: datetime


class ShareOut(BaseModel):
    share_token: str


class PublicNoteOut(BaseModel):
    title: str
    content: str
    tags: list[str]
    note_date: date | None

    model_config = ConfigDict(from_attributes=True)
