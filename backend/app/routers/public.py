from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..deps import get_db
from ..models import Note
from ..schemas import PublicNoteOut

router = APIRouter(prefix="/public", tags=["public"])


@router.get("/notes/{token}", response_model=PublicNoteOut)
def get_public_note(
    token: str,
    db: Session = Depends(get_db),
) -> Note:
    note = db.query(Note).filter(Note.share_token == token).first()
    if note is None or note.archived_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Note not found")
    return note
