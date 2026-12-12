from typing import List
from fastapi import APIRouter, Depends, HTTPException, status, Path, Query
from sqlalchemy.orm import Session
from app.database.connection import get_db
from app.models.user import User
from app.api.deps import get_current_user
from app.schemas.paper import PaperResponse
from app.services.paper_service import PaperService

router = APIRouter(prefix="/api/papers", tags=["Papers"])

@router.get("", response_model=List[PaperResponse], status_code=status.HTTP_200_OK)
def list_papers(
    limit: int = Query(10, ge=1, le=50, description="Maximum number of papers to retrieve"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Retrieve a list of papers from the local corpus.
    """
    service = PaperService(db)
    return service.get_papers(limit=limit)

@router.get("/{paper_id}", response_model=PaperResponse, status_code=status.HTTP_200_OK)
def get_paper_details(
    paper_id: int = Path(..., ge=1, description="Unique positive integer ID of the research paper"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Retrieve full metadata and content for an individual research paper.
    Returns HTTP 404 if the paper does not exist.
    """
    service = PaperService(db)
    paper = service.get_paper_by_id(paper_id=paper_id)
    if not paper:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Paper with ID {paper_id} was not found."
        )
    return paper
