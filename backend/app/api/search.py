from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.connection import get_db
from app.schemas.search import SearchRequest, SearchResponse
from app.services.paper_service import PaperService
from app.services.input_processor import process_research_input

router = APIRouter(prefix="/api/search", tags=["Search"])

@router.post("", response_model=SearchResponse, status_code=status.HTTP_200_OK)
def search_research_papers(
    request: SearchRequest,
    db: Session = Depends(get_db)
):
    """
    Search papers using weighted keyword retrieval across single-line or paragraph research inputs.
    Processes textual research input, executes scoring, and returns ranked Top-K candidate papers.
    """
    try:
        # 1. Input Processing Layer: clean, normalize whitespace, validate length, and resolve input_type
        raw_text = request.get_raw_text()
        research_input = process_research_input(raw_text, input_type=request.input_type)

        # 2. Service & Retrieval Layer: fetch papers and execute retrieval based on mode (lexical default or semantic)
        service = PaperService(db)
        results = service.search_papers(
            research_input=research_input,
            top_k=request.top_k,
            mode=request.mode
        )

        # 3. Format unified response
        return SearchResponse(
            query=research_input.text,
            input_type=research_input.input_type.value,
            mode=request.mode,
            result_count=len(results),
            top_k=request.top_k,
            papers=results
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error executing paper search: {str(e)}"
        )
