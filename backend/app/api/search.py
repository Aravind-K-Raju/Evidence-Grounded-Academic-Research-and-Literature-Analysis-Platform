from typing import Optional
import logging
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session
from app.core.config import DEFAULT_PDF_SEARCH_TOP_K, MAX_PDF_FILE_SIZE_BYTES
from app.database.connection import get_db
from app.models.user import User
from app.models.paper import SearchHistory
from app.api.deps import get_current_user, get_optional_current_user
from app.schemas.search import SearchRequest, SearchResponse
from app.schemas.openalex import LiveSearchRequest, LiveSearchResponse
from app.schemas.federated import FederatedSearchRequest, FederatedSearchResponse
from app.schemas.pdf_search import PdfSearchResponse
from app.services.paper_service import PaperService
from app.services.openalex_service import (
    OpenAlexService,
    get_openalex_service,
    OpenAlexServiceError,
    OpenAlexTimeoutError,
    OpenAlexRateLimitError,
)
from app.services.federated_search_service import (
    FederatedSearchService,
    get_federated_search_service,
    FederatedSearchError,
)
from app.services.input_processor import process_research_input
from app.services.pdf_search_service import PdfSearchService
from app.services.pdf_text_extractor import PdfTooLargeError, PdfValidationError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/search", tags=["Search"])



def _handle_openalex_error(e: OpenAlexServiceError):
    """Map OpenAlex service exceptions to proper HTTP exceptions without leaking secrets."""
    if isinstance(e, OpenAlexTimeoutError):
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=e.message
        )
    elif isinstance(e, OpenAlexRateLimitError):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=e.message
        )
    else:
        raise HTTPException(
            status_code=e.status_code,
            detail=e.message
        )


@router.post("", response_model=SearchResponse, status_code=status.HTTP_200_OK)
def search_research_papers(
    request: SearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Search papers using weighted keyword retrieval across single-line or paragraph research inputs.
    Requires authentication; records queries in the user's personal search history.
    """
    try:
        # 1. Input Processing Layer: clean, normalize whitespace, validate length, and resolve input_type
        raw_text = request.get_raw_text()
        research_input = process_research_input(raw_text, input_type=request.input_type)

        # 2. Service & Retrieval Layer: fetch papers and execute retrieval based on mode
        service = PaperService(db)
        results = service.search_papers(
            research_input=research_input,
            user_id=current_user.id,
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


@router.post(
    "/live",
    response_model=LiveSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Search OpenAlex live research papers"
)
def search_live_papers_post(
    request: LiveSearchRequest,
    current_user: Optional[User] = Depends(get_optional_current_user),
    service: OpenAlexService = Depends(get_openalex_service),
):
    """
    Search OpenAlex live works API using metadata and abstracts only.
    Returns normalized research papers matching the user-provided query.
    Does not insert records into MySQL or modify existing local indexes.
    """
    try:
        return service.search_works(query=request.query, limit=request.limit)
    except OpenAlexServiceError as e:
        _handle_openalex_error(e)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error executing live search: {str(e)}"
        )


@router.get(
    "/live",
    response_model=LiveSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Search OpenAlex live research papers via query parameters"
)
def search_live_papers_get(
    query: str = Query(..., min_length=1, max_length=5000, description="Research topic or search query"),
    limit: int = Query(10, ge=1, le=50, description="Maximum number of works to return (1-50)"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    service: OpenAlexService = Depends(get_openalex_service),
):
    """
    Search OpenAlex live works API using metadata and abstracts only via GET query parameters.
    Returns normalized research papers matching the query.
    Does not insert records into MySQL or modify existing local indexes.
    """
    clean_query = query.strip()
    if not clean_query:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Search query cannot be empty or contain only whitespace."
        )
    try:
        return service.search_works(query=clean_query, limit=limit)
    except OpenAlexServiceError as e:
        _handle_openalex_error(e)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error executing live search: {str(e)}"
        )


@router.post(
    "/federated",
    response_model=FederatedSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Federated paper search combining local hybrid retrieval and OpenAlex"
)
def federated_paper_search(
    request: FederatedSearchRequest,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
    service: FederatedSearchService = Depends(get_federated_search_service),
):
    """
    Federated research paper discovery combining:
    1. Local corpus hybrid retrieval (BM25 + BGE Dense embeddings + FAISS + RRF).
    2. OpenAlex live academic works API.
    3. Cross-corpus deduplication (DOI, arXiv ID, and high-threshold title matching).
    4. Cross-encoder reranking (BAAI/bge-reranker-base) on the unified candidate pool.
    Does not insert or update records in MySQL.
    """
    # Record search history if user is authenticated (safely bounded)
    if current_user is not None:
        try:
            history_entry = SearchHistory(
                user_id=current_user.id,
                query=request.query[:500],
                mode="federated",
                top_k=request.limit,
                input_type="single_line"
            )
            db.add(history_entry)
            db.commit()
        except Exception as e:
            db.rollback()
            logger.warning("Failed to record federated search history for user %s: %s", current_user.id, e)

    try:
        return service.search_federated(db=db, query=request.query, limit=request.limit)
    except FederatedSearchError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)
    except Exception as e:
        logger.error("Internal error during federated search: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error executing federated search: {str(e)}"
        )


@router.post(
    "/pdf",
    response_model=PdfSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Search research papers using an uploaded PDF as temporary query input",
)
async def search_by_pdf(
    file: UploadFile = File(..., description="Machine-readable academic paper PDF"),
    mode: str = Form("federated", description="Retrieval mode: federated, hybrid, semantic, or lexical"),
    top_k: int = Form(DEFAULT_PDF_SEARCH_TOP_K, description="Final number of results to return"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    federated_service: FederatedSearchService = Depends(get_federated_search_service),
):
    """
    Accepts an academic paper PDF as a temporary search input, extracts text in memory,
    identifies its central research topic and research problem, and runs the requested
    retrieval pipeline without retaining the uploaded PDF or adding it to the corpus.
    """
    pdf_bytes = b""
    try:
        chunks = []
        total_read = 0
        read_chunk_size = 1024 * 1024  # 1 MB bounded streaming chunks
        while True:
            chunk = await file.read(read_chunk_size)
            if not chunk:
                break
            total_read += len(chunk)
            if total_read > MAX_PDF_FILE_SIZE_BYTES:
                limit_mb = round(MAX_PDF_FILE_SIZE_BYTES / (1024 * 1024), 1)
                raise PdfTooLargeError(
                    f"Uploaded PDF exceeds the maximum allowed size of {limit_mb} MB."
                )
            chunks.append(chunk)
        pdf_bytes = b"".join(chunks)

        service = PdfSearchService(db=db, federated_service=federated_service)
        return service.search_from_pdf(
            pdf_bytes=pdf_bytes,
            filename=file.filename,
            mode=mode,
            top_k=top_k,
            user_id=current_user.id,
        )
    except PdfValidationError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    except FederatedSearchError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)
    except Exception as e:
        logger.error("Unexpected error during PDF search: %s", type(e).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute PDF-based search: {type(e).__name__}",
        )
    finally:
        pdf_bytes = b""
        await file.close()


