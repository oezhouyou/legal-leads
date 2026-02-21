import re

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.lead import LeadCreatedResponse
from app.services import email as email_service
from app.services import lead as lead_service

router = APIRouter(prefix="/public", tags=["public"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@router.post("/leads", response_model=LeadCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_lead(
    background_tasks: BackgroundTasks,
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: str = Form(...),
    resume: UploadFile = Form(...),
    db: AsyncSession = Depends(get_db),
) -> LeadCreatedResponse:
    # Validate email format
    if not EMAIL_RE.match(email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid email"
        )

    lead = await lead_service.create_lead(db, first_name, last_name, email, resume)

    # Schedule emails in background
    background_tasks.add_task(
        email_service.send_prospect_confirmation, email, first_name
    )
    background_tasks.add_task(
        email_service.send_attorney_notification, first_name, last_name, email
    )

    return LeadCreatedResponse(
        id=lead.id, state=lead.state, created_at=lead.created_at
    )
