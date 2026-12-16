import logging
import os
import re
from typing import List, Optional

from google import genai
from google.genai import types

from app.core.config import (
    GEMINI_API_KEY,
    GEMINI_MODEL_NAME,
    GEMINI_TIMEOUT_SECONDS,
)
from app.schemas.pdf_search import PreparedPdfQuery, TopicProblemRepresentation
from app.services.pdf_text_extractor import PdfExtractionResult

logger = logging.getLogger(__name__)

_TOPIC_PROBLEM_SYSTEM_PROMPT = (
    "You are a scientific literature retrieval query formulator. "
    "Given an excerpt from an academic paper, identify the paper's actual research topic, "
    "central research problem, research objective, and application/evaluation context, ignoring "
    "journal banners, author names, affiliations, and bibliography/reference lists.\n\n"
    "Produce JSON matching the schema with:\n"
    "- paper_title: The exact title of the paper from the opening header (empty string if unclear).\n"
    "- research_topic: Concise name of the main research subject.\n"
    "- central_problem: 1-2 clear sentences explaining WHAT concrete difficulty, gap, or phenomenon "
    "the research attempts to solve and WHY it matters, distinct from any solution technique.\n"
    "- research_objective: The intended research objective.\n"
    "- research_context: Relevant application domain, evaluation setting, secondary cross-domain "
    "case-study contexts, datasets, or experimental scope.\n"
    "- search_query: A concise primary retrieval query (6 to 12 words) describing ONLY the central "
    "research problem and its primary domain. Remember that academic search engines treat words as "
    "conjunctive requirements.\n"
    "- broad_search_query: A broader fallback query (4 to 8 words) expressing the same central "
    "research problem and essential primary domain with fewer, broader terms.\n\n"
    "CRITICAL RULES:\n"
    "1. Distinguish the central research problem from secondary evaluation settings, benchmark names, "
    "and cross-domain case studies. Keep secondary case-study or evaluation settings in research_context, "
    "and EXCLUDE them from search_query and broad_search_query unless that setting is genuinely part "
    "of the central research problem itself.\n"
    "2. Preserve important primary-domain terminology without overgeneralising, and WITHOUT stacking "
    "redundant synonyms, repeated concepts, or turning the title/abstract into a bag of keywords.\n"
    "3. Do NOT include specific model architectures, algorithms, libraries, frameworks, datasets, or "
    "software tools (for example, omit Transformer, BERT, GPT, LLM, RAG, CNN, LSTM, GNN, ResNet, "
    "XGBoost, SVM, LoRA, PyTorch, TensorFlow, FAISS, BM25) in search_query, broad_search_query, "
    "central_problem, or research_objective unless that concept itself is the theoretical object "
    "under study rather than a chosen technique.\n"
    "4. Papers solving the same or closely related research problem using entirely different methodologies "
    "(classical statistical methods, symbolic/ontology approaches, rule-based IR, or neural models) "
    "must remain equally relevant and matchable.\n"
    "5. Do NOT mistake the paper title, author metadata, journal branding, or cited references for the "
    "central research problem.\n"
    "6. Do NOT emit explanations outside the required JSON schema."
)

# Clauses commonly introducing implementation solutions rather than the research problem itself
_SOLUTION_CLAUSE_PATTERNS = [
    re.compile(
        r"\b(?:using|via|by employing|by leveraging|based on|built upon|implemented in|trained with)\s+"
        r"(?:a\s+|an\s+|the\s+)?(?:deep\s+)?(?:transformer|bert|gpt-?\d*|llm|large language model|cnn|"
        r"convolutional neural network|lstm|rnn|gnn|graph neural network|diffusion model|xgboost|svm|"
        r"random forest|lora|peft|rlhf|reinforcement learning|pytorch|tensorflow|faiss|bm25)[^.,;]*",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:transformer|bert|gpt-?\d*|cnn|lstm|gnn|xgboost|pytorch|tensorflow)\b",
        re.IGNORECASE,
    ),
]

_BOILERPLATE_LINE_RE = re.compile(
    r"^(?:www\b|open\b|arxiv:|preprint|published as|proceedings of|copyright|accepted at|corresponding author|"
    r"keywords\s*:|index terms\s*:|https?://|\S+@\S+|doi\s*:|scientific reports\b|nature\.com\b)",
    re.IGNORECASE,
)

_PROBLEM_CUE_RE = re.compile(
    r"\b(?:problem|challenge|investigate|address|study|objective|aim|focus|explore|predict|"
    r"diagnose|detect|forecast|estimate|mitigate|understand|lack of|struggle|limitation|"
    r"motivation|task of|domain|bottleneck|difficulty)\b",
    re.IGNORECASE,
)


def _strip_solution_terms(text: str) -> str:
    """Remove standalone implementation-technique clauses so queries stay problem-focused."""
    cleaned = text
    for pattern in _SOLUTION_CLAUSE_PATTERNS:
        cleaned = pattern.sub(" ", cleaned)
    cleaned = re.sub(r"\s+([,.;:])", r"\1", cleaned)
    return " ".join(cleaned.split()).strip(" ,;:-")


_BROAD_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "into",
    "is", "it", "its", "of", "on", "or", "that", "the", "their", "this", "to",
    "using", "via", "when", "with", "within", "across", "among", "between",
    "study", "approach", "method", "methods", "framework", "system", "analysis",
    "evaluation", "case", "experiment", "experiments",
}


def build_broad_problem_query(
    research_topic: str,
    central_problem: str,
    primary_search_query: str = "",
    max_words: int = 7,
) -> str:
    """
    Construct a concise, broader method-agnostic fallback query (fewer conjunctive terms)
    from the topic and central problem when Gemini omits `broad_search_query` or in fallback mode.
    """
    candidates_source = _strip_solution_terms(f"{research_topic} {central_problem}")
    raw_tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]*", candidates_source)
    selected: List[str] = []
    seen = set()
    for tok in raw_tokens:
        low = tok.lower()
        if len(low) <= 2 or low in _BROAD_STOP_WORDS or low in seen:
            continue
        seen.add(low)
        selected.append(tok)
        if len(selected) >= max_words:
            break

    if not selected:
        fallback_tokens = [t for t in primary_search_query.split() if len(t) > 2][:max_words]
        return " ".join(fallback_tokens).strip() or primary_search_query.strip()

    broad = " ".join(selected).strip()
    if broad.lower() == " ".join(primary_search_query.lower().split()) and len(selected) > 4:
        broad = " ".join(selected[: max(4, len(selected) - 2)])
    return broad[:400]


def build_reranking_problem_query(
    research_topic: str,
    central_problem: str,
    research_objective: str = "",
    research_context: str = "",
    max_chars: int = 750,
) -> str:
    """
    Construct a natural-language research-problem representation for cross-encoder reranking
    from the structured topic, central problem, objective, and context fields without
    introducing methodology preferences.
    """
    parts: List[str] = []
    seen_norm: set[str] = set()

    def _add_segment(prefix: str, value: str) -> None:
        cleaned = " ".join((value or "").split()).strip()
        if not cleaned:
            return
        norm = cleaned.lower().rstrip(".;:")
        if norm in seen_norm:
            return
        # Skip if already substantively contained in a previously added segment
        if any(norm in prev for prev in seen_norm):
            return
        seen_norm.add(norm)
        if not cleaned.endswith((".", "!", "?")):
            cleaned = f"{cleaned}."
        parts.append(f"{prefix}{cleaned}" if prefix else cleaned)

    _add_segment("Research topic: ", research_topic)
    _add_segment("Research problem: ", central_problem)
    _add_segment("Objective: ", research_objective)
    _add_segment("Context: ", research_context)

    combined = " ".join(parts).strip()
    if len(combined) > max_chars:
        combined = combined[:max_chars].rsplit(" ", 1)[0].strip()
        if combined and not combined.endswith((".", "!", "?")):
            combined += "."
    return combined


def build_extractive_fallback(
    extraction: PdfExtractionResult,
    fallback_reason: str,
) -> PreparedPdfQuery:
    """
    Deterministic, problem-focused extractive fallback used when Gemini is not configured,
    times out, or returns an invalid payload. Never claims LLM generation succeeded.
    """
    paragraphs = [p.strip() for p in extraction.focused_excerpt.split("\n\n") if p.strip()]
    usable_paragraphs: List[str] = []
    for para in paragraphs:
        if para == "[...]" or _BOILERPLATE_LINE_RE.match(para):
            continue
        # Remove inline URLs/emails before scoring sentences
        clean_para = re.sub(r"https?://\S+|\S+@\S+", "", para).strip()
        if len(clean_para) >= 15:
            usable_paragraphs.append(clean_para)

    title_candidate = usable_paragraphs[0][:220] if usable_paragraphs else extraction.sanitized_filename
    title_candidate = _strip_solution_terms(title_candidate.split(".")[0])

    # Collect problem/objective-bearing sentences across opening paragraphs
    candidate_sentences: List[str] = []
    for para in usable_paragraphs[:6]:
        # Strip explicit "Abstract" header prefix if present
        para_clean = re.sub(r"^abstract\s*[:.\-]?\s*", "", para, flags=re.IGNORECASE)
        for sent in re.split(r"(?<=[.!?])\s+", para_clean):
            s = sent.strip()
            if 30 <= len(s) <= 320 and not _BOILERPLATE_LINE_RE.match(s):
                candidate_sentences.append(s)

    problem_sentences = [s for s in candidate_sentences if _PROBLEM_CUE_RE.search(s)]
    chosen_problem_raw = problem_sentences[0] if problem_sentences else (
        candidate_sentences[0] if candidate_sentences else title_candidate
    )
    chosen_objective_raw = (
        problem_sentences[1]
        if len(problem_sentences) > 1
        else (candidate_sentences[1] if len(candidate_sentences) > 1 else chosen_problem_raw)
    )

    clean_problem = _strip_solution_terms(chosen_problem_raw) or chosen_problem_raw
    clean_objective = _strip_solution_terms(chosen_objective_raw) or chosen_objective_raw
    context_candidate = ""
    for sent in candidate_sentences:
        if sent not in (chosen_problem_raw, chosen_objective_raw):
            stripped_ctx = _strip_solution_terms(sent) or sent
            if stripped_ctx and stripped_ctx.lower() not in (clean_problem.lower(), clean_objective.lower()):
                context_candidate = stripped_ctx[:350]
                break

    # Construct concise search_query from topic + problem focus (bounded for OpenAlex & BGE)
    parts: List[str] = []
    if title_candidate:
        parts.append(title_candidate)
    if clean_problem and clean_problem.lower() != title_candidate.lower():
        parts.append(clean_problem)

    raw_query = " ".join(parts).strip() or "academic research problem"
    words = raw_query.split()
    if len(words) > 28:
        raw_query = " ".join(words[:28])
    if len(raw_query) > 320:
        raw_query = raw_query[:320].rsplit(" ", 1)[0].strip()

    resolved_topic = title_candidate or "Extracted Research Topic"
    broad_query = build_broad_problem_query(
        research_topic=resolved_topic,
        central_problem=clean_problem,
        primary_search_query=raw_query,
    )
    rerank_query = build_reranking_problem_query(
        research_topic=resolved_topic,
        central_problem=clean_problem,
        research_objective=clean_objective,
        research_context=context_candidate,
    )

    return PreparedPdfQuery(
        research_topic=resolved_topic,
        research_problem=clean_problem,
        research_objective=clean_objective,
        research_context=context_candidate,
        search_query=raw_query,
        broad_search_query=broad_query,
        rerank_query=rerank_query or raw_query,
        preparation_method="fallback_extractive",
        fallback_reason=fallback_reason,
        model_used=None,
    )


def prepare_topic_problem_query(
    extraction: PdfExtractionResult,
    api_key: Optional[str] = None,
    model_name: Optional[str] = None,
    timeout_seconds: int = GEMINI_TIMEOUT_SECONDS,
) -> PreparedPdfQuery:
    """
    Generate a concise, method-agnostic research-topic and problem representation
    using Gemini structured JSON output when configured, or an explicit fallback otherwise.
    """
    resolved_key = (
        api_key
        if api_key is not None
        else (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or GEMINI_API_KEY or "")
    ).strip()
    resolved_model = (model_name or GEMINI_MODEL_NAME or "gemini-2.5-flash").strip()

    if not resolved_key:
        return build_extractive_fallback(
            extraction,
            fallback_reason="GEMINI_API_KEY is not configured; prepared query using local extractive topic/problem fallback.",
        )

    try:
        client = genai.Client(
            api_key=resolved_key,
            http_options=types.HttpOptions(timeout=max(1, int(timeout_seconds)) * 1000),
        )
        user_prompt = (
            "Analyze the following excerpt from an academic paper and extract its paper_title, "
            "research_topic, central_problem, research_objective, research_context, "
            "a concise primary search_query, and a broader fallback broad_search_query.\n\n"
            f"PAPER EXCERPT:\n{extraction.focused_excerpt}"
        )

        response = client.models.generate_content(
            model=resolved_model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=_TOPIC_PROBLEM_SYSTEM_PROMPT,
                temperature=0.1,
                response_mime_type="application/json",
                response_schema=TopicProblemRepresentation,
            ),
        )

        parsed_obj: Optional[TopicProblemRepresentation] = None
        if getattr(response, "parsed", None) is not None:
            if isinstance(response.parsed, TopicProblemRepresentation):
                parsed_obj = response.parsed
            elif isinstance(response.parsed, dict):
                parsed_obj = TopicProblemRepresentation.model_validate(response.parsed)

        if parsed_obj is None:
            raw_text = (getattr(response, "text", None) or "").strip()
            if not raw_text:
                raise ValueError("LLM returned empty structured response.")
            parsed_obj = TopicProblemRepresentation.model_validate_json(raw_text)

        clean_query = " ".join(parsed_obj.search_query.split()).strip()
        if len(clean_query) < 3:
            raise ValueError("LLM produced an empty search_query.")

        clean_topic = parsed_obj.research_topic.strip()
        clean_problem = parsed_obj.central_problem.strip()
        clean_objective = parsed_obj.research_objective.strip()
        clean_context = (parsed_obj.research_context or "").strip()
        clean_paper_title = " ".join((parsed_obj.paper_title or "").split()).strip() or None
        clean_broad = " ".join((parsed_obj.broad_search_query or "").split()).strip()
        if len(clean_broad) < 3:
            clean_broad = build_broad_problem_query(
                research_topic=clean_topic,
                central_problem=clean_problem,
                primary_search_query=clean_query,
            )

        rerank_query = build_reranking_problem_query(
            research_topic=clean_topic,
            central_problem=clean_problem,
            research_objective=clean_objective,
            research_context=clean_context,
        )

        return PreparedPdfQuery(
            research_topic=clean_topic,
            research_problem=clean_problem,
            research_objective=clean_objective,
            research_context=clean_context,
            search_query=clean_query[:400],
            broad_search_query=clean_broad[:400],
            rerank_query=rerank_query or clean_query[:400],
            preparation_method="llm_gemini",
            fallback_reason=None,
            model_used=resolved_model,
            transient_paper_title=clean_paper_title,
        )
    except Exception as e:
        # Never expose keys or raw paper excerpts in logs/user-facing fallback reasons
        err_type = type(e).__name__
        logger.warning("Gemini query preparation unavailable (%s); using extractive fallback.", err_type)
        return build_extractive_fallback(
            extraction,
            fallback_reason=f"LLM preparation unavailable ({err_type}); prepared query using local extractive topic/problem fallback.",
        )
