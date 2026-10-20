from typing import Optional, Any

def normalize_text_spacing(text: Optional[str]) -> str:
    """Trim leading/trailing whitespace and collapse internal repeated whitespace and newlines."""
    if not text:
        return ""
    return " ".join(text.split())

def build_paper_embedding_text(
    title: str,
    abstract: Optional[str] = None,
    keywords: Optional[str] = None
) -> str:
    """
    Constructs a clean, deterministic textual representation of a research paper
    specifically for semantic embedding generation.

    The semantic representation strictly includes ONLY:
    1. Title
    2. Abstract
    3. Categories / Keywords

    It explicitly excludes non-semantic metadata such as authors, publication year,
    venue, DOI, URLs, external IDs, source, and database IDs.
    
    Empty/null fields are handled gracefully without producing the literal string 'None'.
    """
    cleaned_title = normalize_text_spacing(title)
    if not cleaned_title:
        raise ValueError("Paper title cannot be empty or contain only whitespace.")

    parts = [f"Title: {cleaned_title}"]

    cleaned_abstract = normalize_text_spacing(abstract)
    if cleaned_abstract:
        parts.append(f"Abstract: {cleaned_abstract}")

    cleaned_keywords = normalize_text_spacing(keywords)
    if cleaned_keywords:
        parts.append(f"Categories: {cleaned_keywords}")

    return "\n\n".join(parts)

def build_embedding_text_for_paper(paper: Any) -> str:
    """
    Convenience helper that extracts title, abstract, and keywords from a Paper ORM
    instance, Pydantic schema, or dict, ensuring only content fields are used.
    """
    if isinstance(paper, dict):
        title = paper.get("title", "")
        abstract = paper.get("abstract")
        keywords = paper.get("keywords")
    else:
        title = getattr(paper, "title", "")
        abstract = getattr(paper, "abstract", None)
        keywords = getattr(paper, "keywords", None)

    return build_paper_embedding_text(
        title=title,
        abstract=abstract,
        keywords=keywords
    )
