import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings

from app.database import get_db
from app.dependencies import verify_api_key
from app.schemas.lead import (
    LeadDetail,
    LeadListResponse,
    LeadSummary,
    LeadUpdateRequest,
    LeadUpdateResponse,
    ResumeInfo,
)
from app.services import lead as lead_service

router = APIRouter(
    prefix="/internal",
    tags=["internal"],
    dependencies=[Depends(verify_api_key)],
)


@router.get("/leads", response_model=LeadListResponse)
async def list_leads(
    state: str | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> LeadListResponse:
    leads, total = await lead_service.list_leads(db, state=state, limit=limit, offset=offset)
    return LeadListResponse(
        items=[LeadSummary.model_validate(lead) for lead in leads],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/leads/{lead_id}", response_model=LeadDetail)
async def get_lead(
    lead_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> LeadDetail:
    lead = await lead_service.get_lead(db, lead_id)
    return LeadDetail(
        id=lead.id,
        first_name=lead.first_name,
        last_name=lead.last_name,
        email=lead.email,
        state=lead.state,
        created_at=lead.created_at,
        updated_at=lead.updated_at,
        reached_out_at=lead.reached_out_at,
        resume=ResumeInfo(
            filename=lead.resume_filename,
            content_type=lead.resume_content_type,
            size_bytes=lead.resume_size_bytes,
            download_url=f"/internal/leads/{lead.id}/resume",
        ),
    )


@router.patch("/leads/{lead_id}", response_model=LeadUpdateResponse)
async def update_lead(
    lead_id: uuid.UUID,
    body: LeadUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> LeadUpdateResponse:
    lead = await lead_service.update_lead_state(db, lead_id, body.state)
    return LeadUpdateResponse.model_validate(lead)


@router.get("/leads/{lead_id}/resume")
async def download_resume(
    lead_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    lead = await lead_service.get_lead(db, lead_id)

    # Validate the stored path is within the configured storage directory
    real_path = os.path.realpath(lead.resume_path)
    storage_dir = os.path.realpath(settings.resume_storage_dir)
    if not real_path.startswith(storage_dir + os.sep):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Resume file not found"
        )

    return FileResponse(
        path=real_path,
        filename=lead.resume_filename,
        media_type=lead.resume_content_type or "application/octet-stream",
    )
