from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.connection import get_db
from app.schemas.search import DashboardResponse
from app.services.paper_service import PaperService

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])

@router.get("", response_model=DashboardResponse, status_code=status.HTTP_200_OK)
def get_dashboard_summary(db: Session = Depends(get_db)):
    """
    Retrieve dashboard statistics including total papers count,
    total searches conducted, and recent search history.
    """
    try:
        service = PaperService(db)
        return service.get_dashboard_data()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch dashboard statistics: {str(e)}"
        )
