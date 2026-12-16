from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.connection import Base, SessionLocal
from app.main import app
from app.models.paper import Paper, SearchHistory
from app.models.user import User
from app.schemas.federated import FederatedPaperResult, FederatedSearchResponse
from app.services.auth.password import hash_password
from app.services.auth.token import create_access_token
from app.services.federated_deduplication import PdfSourceIdentity, is_self_match
from app.services.federated_search_service import FederatedSearchService
from app.schemas.openalex import LiveSearchResponse, OpenAlexPaperResult
from app.services.hybrid_retrieval import HybridSearchResult
from app.services.pdf_query_preparer import (
    _TOPIC_PROBLEM_SYSTEM_PROMPT,
    build_extractive_fallback,
    build_reranking_problem_query,
    prepare_topic_problem_query,
)
from app.services.pdf_search_service import PdfSearchService
from app.services.pdf_text_extractor import (
    PdfEncryptedError,
    PdfExtractionResult,
    PdfInvalidFileError,
    PdfScannedError,
    PdfTooLargeError,
    PdfValidationError,
    extract_text_from_pdf_bytes,
    sanitize_pdf_filename,
)

client = TestClient(app)


def _make_text_pdf(pages: list[str], encrypt_password: str | None = None) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(50, 50, 540, 760), text, fontsize=11)
    if encrypt_password:
        data = doc.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            owner_pw="owner123",
            user_pw=encrypt_password,
        )
    else:
        data = doc.tobytes()
    doc.close()
    return data


def _make_scanned_image_pdf() -> bytes:
    """Create a PDF containing only an image (zero extractable text)."""
    doc = pymupdf.open()
    page = doc.new_page()
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 400, 400), False)
    pix.clear_with(200)
    page.insert_image(pymupdf.Rect(20, 20, 420, 420), pixmap=pix)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture(scope="module")
def pdf_test_user():
    db = SessionLocal()
    email = "pdf_search_test_user@example.com"
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            email=email,
            password_hash=hash_password("PdfSearchPass123!"),
            full_name="PDF Search Tester",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    token = create_access_token(user_id=user.id, email=user.email)
    user_id = user.id
    db.close()
    return {"user_id": user_id, "headers": {"Authorization": f"Bearer {token}"}}


# =============================================================================
# 1. PDF Extraction & Validation Tests
# =============================================================================

def test_extract_valid_text_pdf_preserves_paragraphs_and_metadata():
    pdf_bytes = _make_text_pdf([
        "Early Sepsis Mortality Prediction in Intensive Care Units\n\n"
        "Abstract: Delays in recognizing physiological deterioration lead to high hospital mortality. "
        "We investigate early risk estimation across multi-hour vital-sign trajectories.\n\n"
        "1. Introduction: Accurate screening under noisy hospital telemetry remains a critical healthcare problem.",
        "2. Conclusion: Reliable patient deterioration forecasting enables timely clinical intervention.",
    ])
    res = extract_text_from_pdf_bytes(pdf_bytes, filename="../../secret_dir/sepsis_paper.pdf")
    assert res.sanitized_filename == "sepsis_paper.pdf"
    assert res.page_count == 2
    assert res.usable_pages == 2
    assert "Early Sepsis Mortality Prediction" in res.focused_excerpt
    assert "timely clinical intervention" in res.focused_excerpt


def test_pdf_validation_failures():
    # Invalid extension
    with pytest.raises(PdfInvalidFileError):
        extract_text_from_pdf_bytes(b"%PDF-1.4 content", filename="notes.txt")

    # Empty bytes
    with pytest.raises(PdfInvalidFileError):
        extract_text_from_pdf_bytes(b"", filename="empty.pdf")

    # Bad magic bytes
    with pytest.raises(PdfInvalidFileError):
        extract_text_from_pdf_bytes(b"<html>not a pdf</html>", filename="fake.pdf")

    # Oversized bytes
    with pytest.raises(PdfTooLargeError):
        extract_text_pdf_bytes_small = extract_text_from_pdf_bytes(
            b"%PDF-1.4 " + b"A" * 500,
            filename="big.pdf",
            max_bytes=100,
        )

    # Corrupted PDF
    with pytest.raises(PdfInvalidFileError):
        extract_text_from_pdf_bytes(b"%PDF-1.4\ncorrupted binary stream", filename="corrupt.pdf")

    # Encrypted PDF
    encrypted_bytes = _make_text_pdf(["Confidential clinical study content " * 10], encrypt_password="secret")
    with pytest.raises(PdfEncryptedError):
        extract_text_from_pdf_bytes(encrypted_bytes, filename="locked.pdf")

    # Scanned image-only PDF
    scanned_bytes = _make_scanned_image_pdf()
    with pytest.raises(PdfScannedError) as exc_info:
        extract_text_from_pdf_bytes(scanned_bytes, filename="scanned.pdf")
    assert (
        exc_info.value.message
        == "This PDF contains insufficient extractable text. Please upload a text-based PDF."
    )

    # Excessive page count
    multi_page = _make_text_pdf(["Clinical risk analysis paragraph with sufficient machine text. " * 6] * 5)
    with pytest.raises(PdfValidationError) as pg_exc:
        extract_text_from_pdf_bytes(multi_page, filename="long.pdf", max_pages=3)
    assert "exceeding" in pg_exc.value.message

    # Processing time limit
    with pytest.raises(PdfValidationError) as time_exc:
        extract_text_from_pdf_bytes(multi_page, filename="slow.pdf", max_seconds=-1.0)
    assert "time limit" in time_exc.value.message

    assert sanitize_pdf_filename("../../evil\\path/test.pdf") == "test.pdf"


# =============================================================================
# 2. Topic & Problem Query Preparation (LLM + Explicit Fallback)
# =============================================================================

def test_query_preparation_llm_structured_and_method_agnostic():
    extraction = PdfExtractionResult(
        sanitized_filename="sepsis.pdf",
        page_count=4,
        usable_pages=4,
        total_chars=350,
        focused_excerpt=(
            "Transformers for Early Sepsis Onset Prediction. "
            "Abstract: Detecting sepsis hours before clinical diagnosis in ICU patients is challenging due to "
            "irregular vital signs and imbalanced hospital records. We train a Transformer with PyTorch."
        ),
    )

    fake_response = SimpleNamespace(
        parsed=None,
        text=(
            '{"research_topic": "Clinical sepsis risk prediction", '
            '"central_problem": "Early detection of sepsis onset from noisy irregular ICU vital signs", '
            '"research_objective": "Improve timely clinical screening under imbalanced patient records", '
            '"research_context": "Intensive care telemetry", '
            '"search_query": "early sepsis onset prediction intensive care noisy patient vital signs"}'
        ),
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = fake_response

    with patch("app.services.pdf_query_preparer.genai.Client", return_value=mock_client):
        prepared = prepare_topic_problem_query(extraction, api_key="fake-test-key-not-logged")

    assert prepared.preparation_method == "llm_gemini"
    assert prepared.fallback_reason is None
    assert "sepsis" in prepared.search_query.lower()
    assert "transformer" not in prepared.search_query.lower()
    assert "pytorch" not in prepared.search_query.lower()


def test_query_preparation_fallbacks_when_key_missing_malformed_or_timeout():
    extraction = PdfExtractionResult(
        sanitized_filename="soil_moisture.pdf",
        page_count=2,
        usable_pages=2,
        total_chars=400,
        focused_excerpt=(
            "Forecasting Agricultural Drought Using Transformer Networks\n\n"
            "Abstract: Estimating seasonal soil moisture deficit across arid farming regions remains a hard problem "
            "using Transformer models implemented in PyTorch. Our objective is improving regional drought resilience."
        ),
    )

    # 1. Missing API key -> explicit fallback
    missing_res = prepare_topic_problem_query(extraction, api_key="")
    assert missing_res.preparation_method == "fallback_extractive"
    assert missing_res.fallback_reason is not None and "not configured" in missing_res.fallback_reason
    assert "transformer" not in missing_res.search_query.lower()
    assert "drought" in missing_res.search_query.lower() or "soil moisture" in missing_res.search_query.lower()

    # 2. Malformed JSON from Gemini -> explicit fallback
    bad_client = MagicMock()
    bad_client.models.generate_content.return_value = SimpleNamespace(parsed=None, text="{not valid json")
    with patch("app.services.pdf_query_preparer.genai.Client", return_value=bad_client):
        malformed_res = prepare_topic_problem_query(extraction, api_key="fake-key")
    assert malformed_res.preparation_method == "fallback_extractive"
    assert "fallback" in (malformed_res.fallback_reason or "").lower()

    # 3. External timeout -> explicit fallback
    timeout_client = MagicMock()
    timeout_client.models.generate_content.side_effect = TimeoutError("Upstream timed out")
    with patch("app.services.pdf_query_preparer.genai.Client", return_value=timeout_client):
        timeout_res = prepare_topic_problem_query(extraction, api_key="fake-key")
    assert timeout_res.preparation_method == "fallback_extractive"
    assert "TimeoutError" in (timeout_res.fallback_reason or "")


# =============================================================================
# 3. Retrieval Pipeline, Non-Method-Bias, History & API Endpoint Tests
# =============================================================================

def test_pdf_search_service_routes_prepared_query_and_respects_method_agnostic_relevance():
    sqlite_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=sqlite_engine)
    SqliteSession = sessionmaker(bind=sqlite_engine)
    db = SqliteSession()

    u = User(email="local@test.edu", password_hash="x", is_active=True)
    db.add(u)
    # Relevant topic using DIFFERENT methodology (logistic regression / survival analysis)
    p_rel = Paper(
        title="Early Sepsis Detection in ICU Patients via Logistic Regression",
        abstract="Early prediction of sepsis onset from hospital vital signs improves critical care survival.",
        publication_year=2023,
        venue="AMIA",
    )
    # Off-topic paper using SAME architecture name ("Transformer")
    p_off = Paper(
        title="Transformer Architectures for Astronomical Star Classification",
        abstract="Applying transformer encoders to photometric light curves.",
        publication_year=2025,
        venue="NeurIPS",
    )
    db.add_all([p_rel, p_off])
    db.commit()

    pdf_bytes = _make_text_pdf([
        "Early Sepsis Onset Prediction Using Vision Transformers\n\n"
        "Abstract: Timely prediction of sepsis in intensive care units from clinical vital signs "
        "is an urgent healthcare challenge."
    ])

    # A. Local lexical mode retrieves different-methodology relevant paper naturally & records PDF history without storing PDF text
    service = PdfSearchService(db=db)
    with patch("app.services.pdf_search_service.prepare_topic_problem_query") as mock_prep:
        mock_prep.return_value = build_extractive_fallback(
            extract_text_from_pdf_bytes(pdf_bytes, "sepsis.pdf"),
            fallback_reason="test fallback",
        )
        local_resp = service.search_from_pdf(
            pdf_bytes=pdf_bytes,
            filename="sepsis.pdf",
            mode="lexical",
            top_k=15,
            user_id=u.id,
        )

    assert local_resp.mode == "lexical"
    assert local_resp.input_type == "pdf"
    assert local_resp.result_count == 1
    assert local_resp.papers[0].title == p_rel.title  # Logistic regression paper retrieved cleanly!
    # Corpus papers untouched (no permanent ingestion)
    assert db.query(Paper).count() == 2

    hist = db.query(SearchHistory).filter(SearchHistory.user_id == u.id).first()
    assert hist is not None
    assert hist.input_type == "pdf"
    assert hist.mode == "lexical"
    assert hist.top_k == 15
    assert hist.query == local_resp.prepared_query

    # B. Federated mode sends concise prepared query and respects Top-K after dedup/ranking
    fake_fed = MagicMock()
    fed_papers = [
        FederatedPaperResult(
            title=f"Federated Sepsis Paper {i}",
            abstract="Clinical sepsis prediction using statistical models.",
            source="both" if i == 0 else "openalex",
            local_paper_id=p_rel.id if i == 0 else None,
            openalex_id=f"https://openalex.org/W{i}",
            reranker_score=0.95 - i * 0.02,
        )
        for i in range(15)
    ]
    fake_fed.search_federated.return_value = FederatedSearchResponse(
        query="early sepsis onset prediction",
        result_count=15,
        limit=15,
        sources_searched=["local", "openalex"],
        local_count=10,
        openalex_count=10,
        deduplicated_count=1,
        papers=fed_papers,
    )
    fed_service = PdfSearchService(db=db, federated_service=fake_fed)
    fed_resp = fed_service.search_from_pdf(
        pdf_bytes=pdf_bytes,
        filename="sepsis.pdf",
        mode="federated",
        top_k=15,
        user_id=u.id,
    )
    assert fed_resp.mode == "federated"
    assert fed_resp.top_k == 15
    assert fed_resp.result_count == 15
    assert fed_resp.deduplicated_count == 1
    assert fake_fed.search_federated.call_args.kwargs["limit"] == 15
    # Verify concise query passed (not raw PDF dump)
    assert len(fake_fed.search_federated.call_args.kwargs["query"]) <= 400
    db.close()


def test_pdf_search_http_endpoint_auth_validation_and_success(pdf_test_user):
    pdf_bytes = _make_text_pdf([
        "Clinical Decision Support for Hospital Readmission Risk\n\n"
        "Abstract: Reducing preventable thirty day hospital readmissions is a central clinical management challenge. "
        "Hospitals need early risk stratification across diverse patient demographics and comorbidity profiles."
    ])

    # Requires authentication
    unauth = client.post(
        "/api/search/pdf",
        files={"file": ("study.pdf", pdf_bytes, "application/pdf")},
    )
    assert unauth.status_code in (401, 403)

    # Rejects PDF with insufficient extractable text cleanly with 422 and actionable message
    scanned_bytes = _make_scanned_image_pdf()
    scanned_res = client.post(
        "/api/search/pdf",
        headers=pdf_test_user["headers"],
        files={"file": ("scan.pdf", scanned_bytes, "application/pdf")},
        data={"mode": "lexical", "top_k": "15"},
    )
    assert scanned_res.status_code == 422
    assert (
        scanned_res.json()["detail"]
        == "This PDF contains insufficient extractable text. Please upload a text-based PDF."
    )

    # Rejects invalid magic bytes with 400
    bad_magic_res = client.post(
        "/api/search/pdf",
        headers=pdf_test_user["headers"],
        files={"file": ("bad.pdf", b"not-a-pdf", "application/pdf")},
    )
    assert bad_magic_res.status_code == 400

    # Valid lexical PDF search executes cleanly without increasing corpus size
    db = SessionLocal()
    before_count = db.query(Paper).count()
    db.close()

    ok_res = client.post(
        "/api/search/pdf",
        headers=pdf_test_user["headers"],
        files={"file": ("readmission.pdf", pdf_bytes, "application/pdf")},
        data={"mode": "lexical", "top_k": "15"},
    )
    assert ok_res.status_code == 200
    payload = ok_res.json()
    assert payload["mode"] == "lexical"
    assert payload["input_type"] == "pdf"
    assert payload["top_k"] == 15
    assert payload["source_filename"] == "readmission.pdf"
    assert payload["extracted_page_count"] == 1
    assert payload["preparation_method"] in ("llm_gemini", "fallback_extractive")
    assert len(payload["papers"]) <= 15

    db = SessionLocal()
    after_count = db.query(Paper).count()
    db.close()
    assert after_count == before_count


# =============================================================================
# 4. Structured Context, Self-Match Exclusion, Neutrality & Integration Tests
# =============================================================================

def test_query_preparation_preserves_structured_context_and_builds_rerank_query():
    extraction = PdfExtractionResult(
        sanitized_filename="trademark_clauses.pdf",
        page_count=5,
        usable_pages=5,
        total_chars=500,
        focused_excerpt=(
            "Semantic clause retrieval for trademark law using transformer encoders and lexical baselines: "
            "a cross-domain agri-robotics compliance case study\n\n"
            "Abstract: Relevant statutory obligations and exceptions are buried in long legal texts and users "
            "often lack exact terminology for keyword search."
        ),
    )

    fake_response = SimpleNamespace(
        parsed=None,
        text=(
            '{"paper_title": "Semantic clause retrieval for trademark law using transformer encoders and lexical baselines: a cross-domain agri-robotics compliance case study", '
            '"research_topic": "Legal clause and statutory obligation retrieval", '
            '"central_problem": "Retrieving relevant statutory obligations, exceptions, and procedures when users do not know exact legal terminology", '
            '"research_objective": "Evaluate clause-level semantic retrieval across trademark law and cross-domain regulatory compliance", '
            '"research_context": "Trademark Ordinance statutes and agri-robotics regulatory compliance", '
            '"search_query": "semantic retrieval of statutory clauses and regulatory obligations across trademark law and agri-robotics compliance"}'
        ),
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = fake_response

    with patch("app.services.pdf_query_preparer.genai.Client", return_value=mock_client):
        prepared = prepare_topic_problem_query(extraction, api_key="fake-test-key")

    assert prepared.preparation_method == "llm_gemini"
    assert prepared.research_context == "Trademark Ordinance statutes and agri-robotics regulatory compliance"
    assert "trademark law" in prepared.search_query.lower()
    assert "agri-robotics" in prepared.search_query.lower()
    assert "transformer" not in prepared.search_query.lower()
    # Natural-language reranking query preserves all 4 structured problem fields
    assert "Legal clause and statutory obligation retrieval" in prepared.rerank_query
    assert "statutory obligations, exceptions, and procedures" in prepared.rerank_query
    assert "Trademark Ordinance statutes" in prepared.rerank_query
    assert "Evaluate clause-level semantic retrieval" in prepared.rerank_query
    # Broad fallback query is populated and method-agnostic
    assert prepared.broad_search_query != ""
    assert "transformer" not in prepared.broad_search_query.lower()
    # Prompt instructions enforce method-agnosticism and separate secondary case studies
    assert "different methodologies" in _TOPIC_PROBLEM_SYSTEM_PROMPT.lower()
    assert "overgeneralising" in _TOPIC_PROBLEM_SYSTEM_PROMPT.lower()
    assert "secondary evaluation settings" in _TOPIC_PROBLEM_SYSTEM_PROMPT.lower()

    # Fallback also preserves research_context, broad_search_query, rerank_query, and strips journal banners like "www OPEN"
    banner_ext = PdfExtractionResult(
        sanitized_filename="banner.pdf",
        page_count=2,
        usable_pages=2,
        total_chars=300,
        focused_excerpt=(
            "www OPEN\n\n"
            "Retrieving Regulatory Obligations Across Trademark Statutes\n\n"
            "Abstract: Finding buried statutory exceptions in long legal texts remains difficult when users lack exact terminology. "
            "Our objective is improving clause-level regulatory compliance search across diverse domains."
        ),
    )
    fb = build_extractive_fallback(banner_ext, fallback_reason="missing key")
    assert fb.preparation_method == "fallback_extractive"
    assert not fb.research_topic.lower().startswith("www")
    assert fb.research_context != ""
    assert fb.broad_search_query != ""
    assert "Research problem:" in fb.rerank_query


def test_structured_query_separation_preserves_case_study_only_in_context_and_rerank():
    """Test G: Secondary case-study context stays in research_context & rerank_query, not in retrieval queries."""
    extraction = PdfExtractionResult(
        sanitized_filename="clause_retrieval.pdf",
        page_count=4,
        usable_pages=4,
        total_chars=450,
        focused_excerpt=(
            "Semantic clause retrieval for trademark law using transformer encoders and lexical baselines: "
            "a cross-domain agri-robotics compliance case study\n\n"
            "Abstract: Relevant statutory obligations and exceptions are buried in long legal documents when users "
            "lack exact legal keywords. Evaluated on Trademark Ordinance statutes and an agri-robotics compliance corpus."
        ),
    )
    fake_response = SimpleNamespace(
        parsed=None,
        text=(
            '{"paper_title": "Semantic clause retrieval for trademark law using transformer encoders and lexical baselines: a cross-domain agri-robotics compliance case study", '
            '"research_topic": "Semantic legal clause and statutory obligation retrieval", '
            '"central_problem": "Locating relevant statutory obligations, exceptions, and procedures in long legal texts when users lack exact legal terminology", '
            '"research_objective": "Improve clause-level retrieval from statutory and regulatory legal documents", '
            '"research_context": "Trademark Ordinance statutes with a secondary cross-domain agri-robotics compliance case study", '
            '"search_query": "semantic retrieval of legal clauses and statutory obligations in trademark law", '
            '"broad_search_query": "semantic retrieval legal clauses statutory obligations"}'
        ),
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = fake_response

    with patch("app.services.pdf_query_preparer.genai.Client", return_value=mock_client):
        prepared = prepare_topic_problem_query(extraction, api_key="fake-test-key")

    assert "agri-robotics" in prepared.research_context.lower()
    assert "agri-robotics" in prepared.rerank_query.lower()
    assert "agri-robotics" not in prepared.search_query.lower()
    assert "agri-robotics" not in prepared.broad_search_query.lower()
    assert "transformer" not in prepared.search_query.lower()
    assert "transformer" not in prepared.broad_search_query.lower()
    assert "trademark law" in prepared.search_query.lower()
    assert len(prepared.broad_search_query.split()) < len(prepared.search_query.split())


def test_pdf_identity_extraction_and_strict_self_match_rules():
    # Front-matter DOI/arXiv/title are extracted, while cited DOIs in References are ignored
    pdf_bytes = _make_text_pdf([
        "Semantic Clause Retrieval for Trademark Law Compliance\n"
        "DOI: https://doi.org/10.1038/s41598-026-43098-3\n"
        "arXiv:2501.06582v1\n\n"
        "Abstract: Clause-level retrieval is a recurring bottleneck in legal research and regulatory compliance workflows.",
        "References\n[1] Unrelated Cited Paper. https://doi.org/10.9999/cited.paper.1",
    ])
    ext = extract_text_from_pdf_bytes(pdf_bytes, filename="uploaded.pdf")
    assert ext.source_identity is not None
    assert ext.source_identity.doi == "10.1038/s41598-026-43098-3"
    assert ext.source_identity.arxiv_id == "2501.06582"
    assert "Semantic Clause Retrieval for Trademark Law Compliance" in ext.source_identity.all_titles()

    identity = PdfSourceIdentity(
        title="Semantic clause retrieval for trademark law using transformer encoders and lexical baselines: a cross-domain agri-robotics compliance case study",
        doi="10.1038/s41598-026-43098-3",
        arxiv_id="2501.06582",
    )

    # 1. Exact DOI match
    assert is_self_match(
        FederatedPaperResult(title="Slightly Different Published Title", doi="https://doi.org/10.1038/s41598-026-43098-3", source="openalex"),
        identity,
    )[0] is True

    # 2. Exact arXiv ID match
    assert is_self_match(
        FederatedPaperResult(title="Preprint Version Title", doi="10.48550/arXiv.2501.06582v2", source="openalex"),
        identity,
    )[0] is True

    # 3. Exact normalized title match
    assert is_self_match(
        FederatedPaperResult(
            title="semantic clause retrieval for trademark law using transformer encoders and lexical baselines a cross domain agri robotics compliance case study!",
            source="local",
        ),
        identity,
    )[0] is True

    # 4. Different paper with a similar title must NOT be excluded
    assert is_self_match(
        FederatedPaperResult(
            title="Semantic clause retrieval for patent law using statistical baselines",
            source="openalex",
        ),
        identity,
    )[0] is False

    # 5. Different paper by the same authors must NOT be excluded
    assert is_self_match(
        FederatedPaperResult(
            title="Evaluating Patent Validity Retrieval Benchmarks",
            authors="Qadeer Hashir, M. Author",
            doi="10.1038/s41598-026-99999-9",
            source="openalex",
        ),
        identity,
    )[0] is False


_DISTINCT_DOMAINS = [
    "Trademark Infringement Detection",
    "Patent Claim Boundary Matching",
    "Food Safety Regulation Indexing",
    "Agricultural Machinery Compliance",
    "Environmental Permit Auditing",
    "Maritime Customs Tariff Lookup",
    "Financial Disclosure Verification",
    "Healthcare Privacy Statute Search",
]


def test_federated_self_match_exclusion_replenishes_from_local_and_openalex():
    identity = PdfSourceIdentity(
        title="Semantic clause retrieval for trademark law using transformer encoders and lexical baselines: a cross-domain agri-robotics compliance case study",
        doi="10.1038/s41598-026-43098-3",
    )

    # Self-match present in BOTH local and OpenAlex, plus 16 distinct eligible papers
    mock_hybrid = MagicMock()
    mock_hybrid.search_hybrid.return_value = [
        HybridSearchResult(
            paper=Paper(
                id=1,
                title="Semantic clause retrieval for trademark law using transformer encoders and lexical baselines: a cross-domain agri-robotics compliance case study",
                abstract="Self match in local.",
                doi="10.1038/s41598-026-43098-3",
            ),
            hybrid_score=0.99,
        ),
        *[
            HybridSearchResult(
                paper=Paper(
                    id=i + 2,
                    title=f"Local {_DISTINCT_DOMAINS[i]} Study",
                    abstract="Legal retrieval.",
                    doi=f"10.1000/loc.{i}",
                ),
                hybrid_score=0.8 - i * 0.02,
            )
            for i in range(8)
        ],
    ]

    mock_openalex = MagicMock()
    mock_openalex.search_works.return_value = LiveSearchResponse(
        query="legal clause retrieval",
        source="OpenAlex",
        result_count=9,
        limit=20,
        papers=[
            OpenAlexPaperResult(
                openalex_id="W7133853426",
                title="Semantic clause retrieval for trademark law using transformer encoders and lexical baselines: a cross-domain agri-robotics compliance case study",
                abstract="Self match in OpenAlex.",
                doi="https://doi.org/10.1038/s41598-026-43098-3",
                source="OpenAlex",
            ),
            *[
                OpenAlexPaperResult(
                    openalex_id=f"W{100 + i}",
                    title=f"OpenAlex {_DISTINCT_DOMAINS[i]} Benchmark",
                    abstract="Legal compliance clause retrieval.",
                    doi=f"https://doi.org/10.2000/oa.{i}",
                    source="OpenAlex",
                )
                for i in range(8)
            ],
        ],
    )

    mock_reranker = MagicMock()
    mock_reranker.rerank_pairs.side_effect = lambda query, papers: [5.0 - idx * 0.1 for idx in range(len(papers))]

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker,
    )

    res = service.search_federated(
        db=MagicMock(),
        query="legal clause retrieval",
        limit=15,
        rerank_query="Research problem: Retrieving statutory clauses when users lack exact terminology.",
        exclude_identity=identity,
    )

    assert res.result_count == 15
    assert all("trademark law using transformer encoders" not in p.title.lower() for p in res.papers)
    assert mock_reranker.rerank_pairs.call_args.kwargs["query"].startswith("Research problem:")


def test_methodology_neutrality_across_competing_approaches():
    """Papers addressing the same problem via statistical, ontology, or transformer methods remain equally eligible."""
    mock_hybrid = MagicMock()
    mock_hybrid.search_hybrid.return_value = [
        HybridSearchResult(
            paper=Paper(
                id=1,
                title="Statutory Clause Search via BM25 and Logistic Regression",
                abstract="Solves the problem of locating buried legal obligations when users lack exact statutory terms.",
                keywords="legal IR, logistic regression",
            ),
            hybrid_score=0.70,
        ),
        HybridSearchResult(
            paper=Paper(
                id=2,
                title="Legal Ontology Alignment for Regulatory Clause Discovery",
                abstract="Addresses difficulty of finding compliance exceptions across statutes using formal ontologies.",
                keywords="legal ontologies, compliance",
            ),
            hybrid_score=0.68,
        ),
    ]
    mock_openalex = MagicMock()
    mock_openalex.search_works.return_value = LiveSearchResponse(
        query="statutory clause retrieval",
        source="OpenAlex",
        result_count=1,
        limit=20,
        papers=[
            OpenAlexPaperResult(
                openalex_id="W900",
                title="Transformer Encoders for Legal Clause Search",
                abstract="Addresses locating regulatory clauses using neural encoders.",
                keywords=["Transformer", "LLM", "RAG"],
                source="OpenAlex",
            )
        ],
    )

    # Reranker judges problem alignment without any code-level penalty/bonus on methodology
    mock_reranker = MagicMock()
    mock_reranker.rerank_pairs.side_effect = lambda query, papers: [
        4.8 if "logistic regression" in p.title.lower() else (4.6 if "ontology" in p.title.lower() else 3.2)
        for p in papers
    ]

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker,
    )
    res = service.search_federated(
        db=MagicMock(),
        query="statutory clause retrieval for legal compliance",
        limit=3,
        rerank_query="Research problem: Locating buried statutory obligations when users lack exact legal terms.",
    )
    assert [p.title for p in res.papers] == [
        "Statutory Clause Search via BM25 and Logistic Regression",
        "Legal Ontology Alignment for Regulatory Clause Discovery",
        "Transformer Encoders for Legal Clause Search",
    ]


def test_methodology_neutrality_during_openalex_fallback():
    """Test H: Competing methodologies remain eligible when OpenAlex fallback runs."""
    mock_hybrid = MagicMock()
    mock_hybrid.search_hybrid.return_value = []

    mock_openalex = MagicMock()
    mock_openalex.search_works.side_effect = [
        LiveSearchResponse(query="primary", source="OpenAlex", result_count=0, limit=20, papers=[]),
        LiveSearchResponse(
            query="broad",
            source="OpenAlex",
            result_count=3,
            limit=20,
            papers=[
                OpenAlexPaperResult(
                    openalex_id="W_STAT",
                    title="Statistical Term Weighting for Statutory Clause Search",
                    abstract="Solves buried legal clause discovery without exact keywords.",
                    keywords=["BM25", "TF-IDF"],
                    source="OpenAlex",
                ),
                OpenAlexPaperResult(
                    openalex_id="W_ONTO",
                    title="Rule-Based Ontology Indexing of Regulatory Obligations",
                    abstract="Retrieves statutory obligations and exceptions via formal ontologies.",
                    keywords=["legal ontology"],
                    source="OpenAlex",
                ),
                OpenAlexPaperResult(
                    openalex_id="W_TRANS",
                    title="Neural Encoders for Legal Clause Retrieval",
                    abstract="Retrieves statutory provisions.",
                    keywords=["Transformer", "RAG"],
                    source="OpenAlex",
                ),
            ],
        ),
    ]
    mock_reranker = MagicMock()
    mock_reranker.rerank_pairs.side_effect = lambda query, papers: [
        4.9 if "ontology" in p.title.lower() else (4.5 if "statistical" in p.title.lower() else 3.1)
        for p in papers
    ]

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker,
    )
    res = service.search_federated(
        db=MagicMock(),
        query="semantic retrieval of legal clauses in trademark law",
        broad_query="semantic retrieval legal clauses statutory obligations",
        rerank_query="Research problem: Locating buried statutory obligations when users lack exact keywords.",
        limit=3,
    )

    assert res.openalex_fallback_triggered is True
    assert [p.title for p in res.papers] == [
        "Rule-Based Ontology Indexing of Regulatory Obligations",
        "Statistical Term Weighting for Statutory Clause Search",
        "Neural Encoders for Legal Clause Retrieval",
    ]


def test_end_to_end_federated_pdf_search_integration():
    """
    Full in-memory integration test: PDF extraction -> Gemini query prep ->
    local BM25 + mocked semantic + mocked OpenAlex -> self-match exclusion ->
    deduplication -> cross-encoder reranking with problem representation ->
    Top-15 assembly -> safe search-history persistence.
    """
    sqlite_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=sqlite_engine)
    SqliteSession = sessionmaker(bind=sqlite_engine)
    db = SqliteSession()

    u = User(email="e2e_pdf@test.edu", password_hash="x", is_active=True)
    db.add(u)
    local_papers = [
        Paper(
            id=i + 1,
            title=f"Local Compliance Clause Study {i}",
            abstract="Retrieving statutory obligations and regulatory requirements in legal texts.",
            doi=f"10.1111/local.{i}",
        )
        for i in range(6)
    ]
    # Include a local duplicate of OpenAlex paper 0 and a local self-match
    local_papers.append(
        Paper(
            id=100,
            title="Semantic Clause Retrieval for Trademark Law Compliance",
            abstract="Self-match copy in local corpus.",
            doi="10.1038/s41598-026-43098-3",
        )
    )
    db.add_all(local_papers)
    db.commit()

    pdf_bytes = _make_text_pdf([
        "Semantic Clause Retrieval for Trademark Law Compliance\n"
        "DOI: https://doi.org/10.1038/s41598-026-43098-3\n\n"
        "Abstract: Legal practitioners struggle to retrieve relevant clauses, exceptions, and obligations "
        "across trademark statutes and agri-robotics compliance rules without exact terminology."
    ])

    fake_gemini_resp = SimpleNamespace(
        parsed=None,
        text=(
            '{"paper_title": "Semantic Clause Retrieval for Trademark Law Compliance", '
            '"research_topic": "Legal clause retrieval across statutory and regulatory texts", '
            '"central_problem": "Retrieving obligations and exceptions from long statutes when users lack exact legal terms", '
            '"research_objective": "Improve clause-level retrieval accuracy across trademark law and agri-robotics compliance", '
            '"research_context": "Trademark statutes and agri-robotics regulatory compliance", '
            '"search_query": "semantic retrieval of statutory clauses and regulatory obligations in trademark law and agri-robotics"}'
        ),
    )
    mock_genai_client = MagicMock()
    mock_genai_client.models.generate_content.return_value = fake_gemini_resp

    mock_semantic = MagicMock()
    mock_semantic.validate_query.side_effect = lambda q: q.text if hasattr(q, "text") else str(q)
    mock_semantic.search_semantic.return_value = []

    mock_openalex = MagicMock()
    oa_papers = []
    for i in range(20):
        if i == 4:
            # Uploaded paper itself in OpenAlex
            oa_papers.append(
                OpenAlexPaperResult(
                    openalex_id="W7133853426",
                    title="Semantic Clause Retrieval for Trademark Law Compliance",
                    abstract="Self match in OpenAlex.",
                    doi="https://doi.org/10.1038/s41598-026-43098-3",
                    source="OpenAlex",
                )
            )
        elif i == 0:
            # Cross-source duplicate of local paper 0
            oa_papers.append(
                OpenAlexPaperResult(
                    openalex_id="W_DUP",
                    title="Local Compliance Clause Study 0",
                    abstract="Retrieving statutory obligations and regulatory requirements in legal texts.",
                    doi="https://doi.org/10.1111/local.0",
                    source="OpenAlex",
                )
            )
        else:
            oa_papers.append(
                OpenAlexPaperResult(
                    openalex_id=f"W_OA_{i}",
                    title=f"OpenAlex Statutory Retrieval Study {i}",
                    abstract="Retrieving obligations and exceptions from regulatory texts.",
                    doi=f"https://doi.org/10.2222/oa.{i}",
                    source="OpenAlex",
                )
            )
    mock_openalex.search_works.return_value = LiveSearchResponse(
        query="semantic retrieval of statutory clauses",
        source="OpenAlex",
        result_count=20,
        limit=20,
        papers=oa_papers,
    )

    mock_reranker = MagicMock()
    # Score OpenAlex 15..19 highest to verify full eligible pool reaches cross-encoder
    mock_reranker.rerank_pairs.side_effect = lambda query, papers: [
        10.0 + int(p.title.split()[-1]) if "OpenAlex Statutory Retrieval Study 1" in p.title else 1.0
        for p in papers
    ]

    from app.services.hybrid_retrieval import HybridRetrievalService
    hybrid_svc = HybridRetrievalService(semantic_service=mock_semantic, reranker_service=mock_reranker)
    fed_svc = FederatedSearchService(
        hybrid_service=hybrid_svc,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker,
    )
    pdf_svc = PdfSearchService(db=db, federated_service=fed_svc)

    with patch("app.services.pdf_query_preparer.genai.Client", return_value=mock_genai_client):
        resp = pdf_svc.search_from_pdf(
            pdf_bytes=pdf_bytes,
            filename="trademark.pdf",
            mode="federated",
            top_k=15,
            user_id=u.id,
        )

    assert resp.result_count == 15
    assert resp.top_k == 15
    # Self-match is excluded prior to deduplication, so deduplicated_count reflects W_DUP only
    assert resp.deduplicated_count == 1
    assert resp.openalex_excluded_self_count == 1
    assert resp.eligible_openalex_count == 19
    assert resp.eligible_local_count == 6
    assert resp.reranked_count == 24
    assert resp.research_context == "Trademark statutes and agri-robotics regulatory compliance"
    # Self-match excluded from both OpenAlex and local
    assert all("Semantic Clause Retrieval for Trademark Law Compliance" != p.title for p in resp.papers)
    # Cross-encoder received natural-language problem representation, not just short search_query
    rerank_q = mock_reranker.rerank_pairs.call_args.kwargs["query"]
    assert "Research problem:" in rerank_q
    assert "Trademark statutes and agri-robotics regulatory compliance" in rerank_q
    # OpenAlex rank 19 survived into Top-15
    assert resp.papers[0].title == "OpenAlex Statutory Retrieval Study 19"
    # SearchHistory persisted ONLY concise retrieval query, no DOI/title/PDF text
    hist = db.query(SearchHistory).filter(SearchHistory.user_id == u.id).first()
    assert hist is not None
    assert hist.query == resp.prepared_query
    assert hist.mode == "federated"
    assert hist.top_k == 15
    assert hist.input_type == "pdf"
    assert "10.1038" not in hist.query
    db.close()


def test_local_mode_self_match_exclusion_and_replenishment():
    sqlite_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=sqlite_engine)
    SqliteSession = sessionmaker(bind=sqlite_engine)
    db = SqliteSession()

    p_self = Paper(
        id=1,
        title="Early Sepsis Detection via Statistical Survival Modeling",
        abstract="Sepsis prediction from clinical vital signs in intensive care.",
        doi="10.1000/sepsis.local",
    )
    p_other_1 = Paper(
        id=2,
        title="Intensive Care Sepsis Risk Stratification Using Logistic Models",
        abstract="Predicting sepsis onset from clinical vital signs.",
        doi="10.1000/sepsis.other1",
    )
    p_other_2 = Paper(
        id=3,
        title="Hospital Deterioration Forecasting Across Vital Signs",
        abstract="Early sepsis warning from clinical vital signs.",
        doi="10.1000/sepsis.other2",
    )
    db.add_all([p_self, p_other_1, p_other_2])
    db.commit()

    pdf_bytes = _make_text_pdf([
        "Early Sepsis Detection via Statistical Survival Modeling\n"
        "DOI: https://doi.org/10.1000/sepsis.local\n\n"
        "Abstract: Timely prediction of sepsis onset from clinical vital signs in intensive care."
    ])

    service = PdfSearchService(db=db)
    with patch("app.services.pdf_search_service.prepare_topic_problem_query") as mock_prep:
        mock_prep.return_value = build_extractive_fallback(
            extract_text_from_pdf_bytes(pdf_bytes, "sepsis.pdf"),
            fallback_reason="test",
        )
        resp = service.search_from_pdf(
            pdf_bytes=pdf_bytes,
            filename="sepsis.pdf",
            mode="lexical",
            top_k=2,
            user_id=None,
        )

    assert resp.result_count == 2
    assert all(p.title != p_self.title for p in resp.papers)
    db.close()
