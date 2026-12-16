from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field

class ResearchInputType(str, Enum):
    SINGLE_LINE = "single_line"
    PARAGRAPH = "paragraph"
    PDF = "pdf"

class ResearchInput(BaseModel):
    text: str = Field(..., description="Cleaned and normalized research text")
    input_type: ResearchInputType = Field(
        default=ResearchInputType.SINGLE_LINE,
        description="Type of textual research input"
    )
    raw_text: Optional[str] = Field(
        default=None,
        description="Original unnormalized input text"
    )
