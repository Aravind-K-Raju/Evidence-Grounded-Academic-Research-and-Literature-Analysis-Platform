import re
from typing import Optional
from fastapi import HTTPException, status
from app.schemas.research_input import ResearchInput, ResearchInputType

MAX_INPUT_LENGTH = 5000

def normalize_whitespace(text: str) -> str:
    """Normalize internal multiple spaces, tabs, and newlines into single spaces."""
    return " ".join(text.split())

def process_research_input(
    text: Optional[str],
    input_type: Optional[ResearchInputType] = None
) -> ResearchInput:
    """
    Validates, normalizes whitespace, and prepares a clean ResearchInput object for retrieval.
    
    Responsibilities:
    - Rejects empty or whitespace-only inputs with 422 Unprocessable Entity
    - Enforces maximum character length limit (MAX_INPUT_LENGTH = 5000)
    - Trims leading and trailing whitespace
    - Normalizes internal redundant whitespace
    - Assigns the requested input_type (defaults to SINGLE_LINE if omitted)
    """
    if text is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Research input text cannot be null or omitted."
        )
    
    trimmed = text.strip()
    if not trimmed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Search query cannot be empty or whitespace only"
        )
    
    if len(trimmed) > MAX_INPUT_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Research input exceeds maximum allowed length of {MAX_INPUT_LENGTH} characters."
        )
    
    normalized = normalize_whitespace(trimmed)
    resolved_type = input_type if input_type is not None else ResearchInputType.SINGLE_LINE
    
    return ResearchInput(
        text=normalized,
        input_type=resolved_type,
        raw_text=trimmed
    )
