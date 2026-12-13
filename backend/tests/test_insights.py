import pytest
from datetime import datetime
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database.connection import SessionLocal, Base
from app.models.paper import Paper
from app.models.user import User
from app.services.auth.token import create_access_token
from app.services.auth.password import hash_password
from app.services.insight_service import InsightService
from app.schemas.insights import (
    ResearchInsightsResponse,
    CorpusOverview,
    ResearchGap,
    TechnologyInsight,
    ResearchLimitation,
)

client = TestClient(app)

@pytest.fixture(scope="session", autouse=True)
def setup_insights_test_auth():
    db = SessionLocal()
    user = db.query(User).filter(User.email == "insights_test_user@example.com").first()
    if not user:
        user = User(
            email="insights_test_user@example.com",
            password_hash=hash_password("InsightsPassword123!"),
            full_name="Insights Test User",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    token = create_access_token(user_id=user.id, email=user.email)
    client.headers = {"Authorization": f"Bearer {token}"}
    db.close()
    yield
    client.headers = {}


def test_get_dashboard_includes_insights():
    """Verify that GET /api/dashboard returns backward-compatible fields along with insights."""
    response = client.get("/api/dashboard")
    assert response.status_code == 200
    data = response.json()

    assert "total_papers" in data
    assert "total_searches" in data
    assert "recent_searches" in data
    assert "insights" in data
    assert data["insights"] is not None

    insights = data["insights"]
    assert "corpus_overview" in insights
    assert "research_gaps" in insights
    assert "technologies_and_methods" in insights
    assert "research_limitations" in insights
    assert "methodology_note" in insights


def test_get_research_insights_endpoint():
    """Verify dedicated GET /api/dashboard/insights endpoint schema and content."""
    response = client.get("/api/dashboard/insights")
    assert response.status_code == 200
    data = response.json()

    # Validate top-level response schema
    assert "corpus_overview" in data
    overview = data["corpus_overview"]
    assert overview["total_papers"] == 1350
    assert overview["papers_with_abstracts"] == 1350
    assert overview["papers_without_abstracts"] == 0
    assert overview["abstract_coverage_percentage"] == 100.0
    assert isinstance(overview["year_distribution"], list)
    assert len(overview["year_distribution"]) > 0
    assert isinstance(overview["top_topics"], list)
    assert len(overview["top_topics"]) > 0

    # Validate research gaps
    assert isinstance(data["research_gaps"], list)
    assert len(data["research_gaps"]) > 0
    first_gap = data["research_gaps"][0]
    assert "title" in first_gap
    assert "description" in first_gap
    assert "abstract_excerpt" in first_gap
    assert "gap_reasoning" in first_gap
    assert "confidence_score" in first_gap
    assert "confidence_level" in first_gap
    assert first_gap["confidence_score"] >= 0.0 and first_gap["confidence_score"] <= 1.0
    assert len(first_gap["supporting_papers"]) > 0
    assert first_gap["supporting_papers"][0]["paper_id"] > 0

    # Validate technologies and methods
    assert isinstance(data["technologies_and_methods"], list)
    assert len(data["technologies_and_methods"]) > 0
    first_tech = data["technologies_and_methods"][0]
    assert "name" in first_tech
    assert "category" in first_tech
    assert "paper_count" in first_tech
    assert first_tech["paper_count"] > 0
    assert "cautionary_note" in first_tech
    assert len(first_tech["sample_papers"]) > 0

    # Validate research limitations
    assert isinstance(data["research_limitations"], list)
    assert len(data["research_limitations"]) > 0
    first_lim = data["research_limitations"][0]
    assert "summary" in first_lim
    assert "abstract_excerpt" in first_lim
    assert "paper_id" in first_lim
    assert first_lim["attribution_type"] in ["Author Stated", "Empirical Scope"]

    # Validate methodology note
    assert "Methodology & Corpus Boundaries" in data["methodology_note"]
    assert "1,350" in data["methodology_note"] or "local" in data["methodology_note"]


def test_insight_service_caching():
    """Verify that repeated requests hit in-memory cache and execute instantaneously."""
    db = SessionLocal()
    service = InsightService(db)

    # First fetch (or already cached)
    insights1 = service.get_insights(force_refresh=False)
    # Second fetch
    insights2 = service.get_insights(force_refresh=False)

    assert insights1 is insights2
    db.close()


def test_insight_service_force_refresh():
    """Verify that force_refresh=True recomputes insights successfully."""
    response = client.get("/api/dashboard/insights?force_refresh=true")
    assert response.status_code == 200
    data = response.json()
    assert data["corpus_overview"]["total_papers"] == 1350


def test_insight_service_empty_corpus_handling():
    """Verify behavior on an empty database (zero papers)."""
    # Use in-memory SQLite database
    sqlite_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=sqlite_engine)
    SqliteSession = sessionmaker(bind=sqlite_engine)
    empty_db = SqliteSession()

    service = InsightService(empty_db)
    insights = service.get_insights(force_refresh=True)

    assert insights.corpus_overview.total_papers == 0
    assert insights.corpus_overview.papers_with_abstracts == 0
    assert insights.corpus_overview.papers_without_abstracts == 0
    assert insights.corpus_overview.abstract_coverage_percentage == 0.0
    assert insights.corpus_overview.year_distribution == []
    assert insights.corpus_overview.top_topics == []
    assert insights.research_gaps == []
    assert insights.technologies_and_methods == []
    assert insights.research_limitations == []
    assert "Methodology" in insights.methodology_note
    empty_db.close()


def test_insight_service_missing_and_malformed_metadata():
    """Verify robust handling when abstracts or publication years are missing or whitespace."""
    sqlite_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=sqlite_engine)
    SqliteSession = sessionmaker(bind=sqlite_engine)
    sparse_db = SqliteSession()

    p1 = Paper(
        title="Sparse Paper 1",
        abstract=None,
        publication_year=None,
        venue=None,
        keywords=None,
    )
    p2 = Paper(
        title="Sparse Paper 2",
        abstract="   ",
        publication_year=2024,
        venue="ACM SIGMOD",
        keywords="cs.DB",
    )
    p3 = Paper(
        title="Sparse Paper 3 with Gap",
        abstract="Building generalizable agents remains an open challenge in robotics.",
        publication_year=2025,
        venue=None,
        keywords="cs.RO, cs.AI",
    )
    sparse_db.add_all([p1, p2, p3])
    sparse_db.commit()

    service = InsightService(sparse_db)
    insights = service.get_insights(force_refresh=True)

    assert insights.corpus_overview.total_papers == 3
    assert insights.corpus_overview.papers_with_abstracts == 1
    assert insights.corpus_overview.papers_without_abstracts == 2
    assert insights.corpus_overview.abstract_coverage_percentage == 33.3
    assert len(insights.corpus_overview.year_distribution) == 2  # 2024 and 2025
    assert len(insights.research_gaps) == 1
    assert "remains an open challenge" in insights.research_gaps[0].abstract_excerpt
    assert insights.research_gaps[0].supporting_papers[0].paper_id == p3.id

    sparse_db.close()


def test_insight_service_technology_year_distribution_and_unique_papers():
    """Verify unique paper counting, yearly breakdown, and limitation categorization without fabricated years."""
    sqlite_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=sqlite_engine)
    SqliteSession = sessionmaker(bind=sqlite_engine)
    db = SqliteSession()

    p1 = Paper(
        title="Transformer Paper 2024",
        abstract="Transformer models and another transformer block improve accuracy. Our method fails to generalize to unseen sensors.",
        publication_year=2024,
        venue="ICLR",
    )
    p2 = Paper(
        title="Transformer Paper 2025",
        abstract="We adapt a transformer encoder for ranking. Existing approaches struggle with long sequences.",
        publication_year=2025,
        venue="NeurIPS",
    )
    p3 = Paper(
        title="Transformer Paper Missing Year",
        abstract="A transformer architecture evaluated on graphs.",
        publication_year=None,
        venue=None,
    )
    db.add_all([p1, p2, p3])
    db.commit()

    service = InsightService(db)
    insights = service.get_insights(force_refresh=True)

    transformer = next((t for t in insights.technologies_and_methods if t.name == "Transformer"), None)
    assert transformer is not None
    # Each matching paper counted once even with multiple occurrences in p1
    assert transformer.paper_count == 3
    # Year distribution includes only papers with valid publication_year (no fabricated year for p3)
    yr_map = {y.year: y.count for y in transformer.year_distribution}
    assert yr_map == {2024: 1, 2025: 1}

    # Verify limitation categories & attribution types
    lim_by_pid = {l.paper_id: l for l in insights.research_limitations}
    assert lim_by_pid[p1.id].limitation_type == "Author-Stated Limitation"
    assert lim_by_pid[p1.id].attribution_type == "Author Stated"
    assert lim_by_pid[p1.id].publication_year == 2024

    assert lim_by_pid[p2.id].limitation_type == "Empirical Scope Boundary"
    assert lim_by_pid[p2.id].attribution_type == "Empirical Scope"
    assert lim_by_pid[p2.id].publication_year == 2025

    # Reset singleton cache so subsequent live-DB tests recompute against MySQL
    InsightService._cached_insights = None
    db.close()


def test_get_technology_supporting_papers_complete_and_unique():
    """Verify targeted supporting-paper endpoint returns all unique matches without truncating to sample size."""
    # Isolated unit test with 6 matching papers (> 4 sample cap)
    sqlite_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=sqlite_engine)
    SqliteSession = sessionmaker(bind=sqlite_engine)
    db = SqliteSession()

    for idx in range(6):
        db.add(
            Paper(
                title=f"Transformer Scaling Study {idx}",
                abstract="Transformer attention and another transformer block.",
                publication_year=2020 + (idx % 3),
                venue="ICML",
            )
        )
    db.add(
        Paper(
            title="Unrelated Graph Paper",
            abstract="Classical shortest-path graph algorithms without deep learning.",
            publication_year=2021,
            venue="SODA",
        )
    )
    db.commit()

    InsightService._cached_insights = None
    service = InsightService(db)
    summary = service.get_insights(force_refresh=True)
    transformer = next(t for t in summary.technologies_and_methods if t.name == "Transformer")
    assert transformer.paper_count == 6
    assert len(transformer.sample_papers) == 4  # Summary stays compact

    full_resp = service.get_technology_supporting_papers(transformer.id)
    assert full_resp is not None
    assert full_resp.paper_count == 6
    assert len(full_resp.papers) == 6
    assert len({p.paper_id for p in full_resp.papers}) == 6
    assert service.get_technology_supporting_papers("tech-does-not-exist") is None

    InsightService._cached_insights = None
    db.close()

    # Live endpoint check on MySQL corpus
    summary_res = client.get("/api/dashboard/insights")
    assert summary_res.status_code == 200
    techs = summary_res.json()["technologies_and_methods"]
    large_tech = next((t for t in techs if t["paper_count"] > len(t["sample_papers"])), techs[0])

    papers_res = client.get(f"/api/dashboard/insights/technologies/{large_tech['id']}/papers")
    assert papers_res.status_code == 200
    payload = papers_res.json()
    assert payload["id"] == large_tech["id"]
    assert payload["paper_count"] == large_tech["paper_count"]
    assert len(payload["papers"]) == large_tech["paper_count"]
    assert len({p["paper_id"] for p in payload["papers"]}) == payload["paper_count"]

    not_found_res = client.get("/api/dashboard/insights/technologies/tech-unknown-item/papers")
    assert not_found_res.status_code == 404
