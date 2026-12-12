from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.database.connection import get_db
from app.models.user import User
from app.api.deps import get_current_user, get_optional_current_user
from app.schemas.search import DashboardResponse
from app.schemas.insights import ResearchInsightsResponse
from app.services.paper_service import PaperService
from app.services.insight_service import InsightService

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])

@router.get("", response_model=DashboardResponse, status_code=status.HTTP_200_OK)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Retrieve user-specific dashboard statistics including total papers count,
    user's total searches conducted, user's recent search history, and research insights.
    """
    try:
        service = PaperService(db)
        return service.get_dashboard_data(user_id=current_user.id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch dashboard statistics: {str(e)}"
        )

@router.get("/insights", response_model=ResearchInsightsResponse, status_code=status.HTTP_200_OK)
def get_research_insights(
    force_refresh: bool = Query(False, description="Bypass cache and recompute insights"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db)
):
    """
    Retrieve research corpus insights including publication trends by year and topic,
    candidate research gaps, frequently referenced methodologies, and explicit limitations.
    All insights are grounded directly in the local paper corpus.
    """
    try:
        service = InsightService(db)
        return service.get_insights(force_refresh=force_refresh)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate research insights: {str(e)}"
        )
