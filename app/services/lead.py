import os
import uuid
from datetime import datetime, timezone

import aiofiles
from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.lead import Lead


ALLOWED_TRANSITIONS = {
    "PENDING": {"REACHED_OUT"},
}


async def save_resume(file: UploadFile) -> tuple[str, str, str | None, int]:
    """Save uploaded resume to disk. Returns (path, filename, content_type, size)."""
    original_filename = file.filename or "resume"
    content_type = file.content_type

    # Validate file type
    if content_type not in settings.allowed_resume_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Allowed: pdf, doc, docx",
        )

    # Read file content
    content = await file.read()
    size = len(content)

    if size > settings.max_resume_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too large. Max {settings.max_resume_bytes // (1024 * 1024)}MB",
        )

    if size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty file",
        )

    # Generate unique filename to avoid collisions
    ext = os.path.splitext(original_filename)[1]
    stored_name = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(settings.resume_storage_dir, stored_name)

    os.makedirs(settings.resume_storage_dir, exist_ok=True)
    async with aiofiles.open(path, "wb") as f:
        await f.write(content)

    return path, original_filename, content_type, size


async def create_lead(
    db: AsyncSession,
    first_name: str,
    last_name: str,
    email: str,
    resume_file: UploadFile,
) -> Lead:
    resume_path, resume_filename, resume_content_type, resume_size = (
        await save_resume(resume_file)
    )

    lead = Lead(
        first_name=first_name,
        last_name=last_name,
        email=email,
        resume_path=resume_path,
        resume_filename=resume_filename,
        resume_content_type=resume_content_type,
        resume_size_bytes=resume_size,
    )
    db.add(lead)
    await db.commit()
    await db.refresh(lead)
    return lead


async def list_leads(
    db: AsyncSession,
    state: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Lead], int]:
    query = select(Lead)
    count_query = select(func.count(Lead.id))

    if state:
        query = query.where(Lead.state == state)
        count_query = count_query.where(Lead.state == state)

    query = query.order_by(Lead.created_at.desc()).limit(limit).offset(offset)

    result = await db.execute(query)
    leads = list(result.scalars().all())

    count_result = await db.execute(count_query)
    total = count_result.scalar_one()

    return leads, total


async def get_lead(db: AsyncSession, lead_id: uuid.UUID) -> Lead:
    result = await db.execute(select(Lead).where(Lead.id == lead_id))
    lead = result.scalar_one_or_none()
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found"
        )
    return lead


async def update_lead_state(
    db: AsyncSession, lead_id: uuid.UUID, new_state: str
) -> Lead:
    lead = await get_lead(db, lead_id)

    allowed = ALLOWED_TRANSITIONS.get(lead.state, set())
    if new_state not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Invalid state transition",
        )

    lead.state = new_state
    lead.updated_at = datetime.now(timezone.utc)
    if new_state == "REACHED_OUT":
        lead.reached_out_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(lead)
    return lead
