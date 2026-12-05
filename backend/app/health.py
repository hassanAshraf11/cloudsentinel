from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_session
from app.schemas import DatabaseHealth, ErrorResponse, Health

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=Health)
def liveness() -> Health:
    return Health()


@router.get("/api/v1/health", response_model=DatabaseHealth, responses={503: {"model": ErrorResponse}})
def readiness(session: Annotated[Session, Depends(get_session)]) -> DatabaseHealth:
    session.execute(text("SELECT 1")).scalar_one()
    return DatabaseHealth()
