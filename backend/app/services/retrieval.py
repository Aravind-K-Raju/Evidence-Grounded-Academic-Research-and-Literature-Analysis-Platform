import math
import re
from typing import List, Tuple, Optional, Union, Dict, Any
from app.models.paper import Paper
from app.schemas.paper import PaperSearchResult
from app.schemas.research_input import ResearchInput

STOP_WORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and",
    "any", "are", "aren't", "as", "at", "be", "because", "been", "before", "being",
    "below", "between", "both", "but", "by", "can't", "cannot", "could", "couldn't",
    "did", "didn't", "do", "does", "doesn't", "doing", "don't", "down", "during",
    "each", "few", "for", "from", "further", "had", "hadn't", "has", "hasn't",
    "have", "haven't", "having", "he", "he'd", "he'll", "he's", "her", "here",
    "here's", "hers", "herself", "him", "himself", "his", "how", "how's", "i",
    "i'd", "i'll", "i'm", "i've", "if", "in", "into", "is", "isn't", "it",
    "it's", "its", "itself", "let's", "me", "more", "most", "mustn't", "my",
    "myself", "no", "nor", "not", "of", "off", "on", "once", "only", "or",
    "other", "ought", "our", "ours", "ourselves", "out", "over", "own", "same",
    "shan't", "she", "she'd", "she'll", "she's", "should", "shouldn't", "so",
    "some", "such", "than", "that", "that's", "the", "their", "theirs", "them",
    "themselves", "then", "there", "there's", "these", "they", "they'd", "they'll",
    "they're", "they've", "this", "those", "through", "to", "too", "under", "until",
    "up", "very", "was", "wasn't", "we", "we'd", "we'll", "we're", "we've",
    "were", "weren't", "what", "what's", "when", "when's", "where", "where's",
    "which", "while", "who", "who's", "whom", "why", "why's", "with", "won't",
    "would", "wouldn't", "you", "you'd", "you'll", "you're", "you've", "your",
    "yours", "yourself", "yourselves"
}

# Configurable field weights for BM25 ranking
WEIGHT_EXACT_QUERY_PHRASE = 5.0
WEIGHT_TITLE = 3.5
WEIGHT_KEYWORDS = 2.5
WEIGHT_ABSTRACT = 1.0

# Default BM25 hyperparameters
BM25_K1 = 1.5
BM25_B = 0.75

def normalize_text(text: Optional[str]) -> str:
    """Normalize input text by lowercasing and removing punctuation/special chars."""
    if not text:
        return ""
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())

def tokenize_query(query: str) -> List[str]:
    """Tokenize query string into filtered, normalized terms."""
    normalized = normalize_text(query)
    tokens = normalized.split()
    # Filter out empty strings and stopwords
    meaningful = [t for t in tokens if t not in STOP_WORDS]
    # If all tokens were stopwords, preserve original tokens
    return meaningful if meaningful else tokens

def generate_abstract_snippet(abstract: Optional[str], tokens: List[str], max_length: int = 180) -> str:
    """Create a relevant snippet around the matched terms or first section of the abstract."""
    if not abstract:
        return ""
    if len(abstract) <= max_length:
        return abstract
    
    # Try finding the first match of any token
    lower_abs = abstract.lower()
    best_pos = -1
    for token in tokens:
        pos = lower_abs.find(token.lower())
        if pos != -1 and (best_pos == -1 or pos < best_pos):
            best_pos = pos
            
    if best_pos == -1 or best_pos < 40:
        return abstract[:max_length].rstrip() + "..."
    
    start = max(0, best_pos - 40)
    end = min(len(abstract), start + max_length)
    snippet = abstract[start:end].strip()
    return f"...{snippet}..."


class SingleFieldBM25:
    """
    BM25 (Okapi) index for a single text field across a corpus of documents.
    Uses non-negative Robertson/Lucene-style IDF: ln(1 + (N - df + 0.5) / (df + 0.5))
    and inverted list posting structures for sub-millisecond scoring.
    """
    def __init__(self, tokenized_corpus: List[List[str]], k1: float = BM25_K1, b: float = BM25_B):
        self.k1 = k1
        self.b = b
        self.num_docs = len(tokenized_corpus)
        self.doc_lens = [len(doc) for doc in tokenized_corpus]
        total_len = sum(self.doc_lens)
        self.avgdl = (total_len / self.num_docs) if self.num_docs > 0 else 1.0

        # Inverted index: term -> list of (doc_index, term_frequency)
        self.inverted_index: Dict[str, List[Tuple[int, int]]] = {}
        # Document frequency: term -> number of docs containing term
        self.df: Dict[str, int] = {}

        for doc_idx, tokens in enumerate(tokenized_corpus):
            if not tokens:
                continue
            tf_map: Dict[str, int] = {}
            for t in tokens:
                tf_map[t] = tf_map.get(t, 0) + 1
            for term, freq in tf_map.items():
                if term not in self.inverted_index:
                    self.inverted_index[term] = []
                    self.df[term] = 0
                self.inverted_index[term].append((doc_idx, freq))
                self.df[term] += 1

        # Precompute IDF for terms in corpus
        self.idf: Dict[str, float] = {}
        for term, doc_freq in self.df.items():
            # Robertson-Spärck Jones non-negative IDF
            self.idf[term] = math.log(1.0 + (self.num_docs - doc_freq + 0.5) / (doc_freq + 0.5))

    def get_term_idf(self, term: str) -> float:
        if term in self.idf:
            return self.idf[term]
        # Query term not in corpus
        return 0.0

    def score_query(self, query_tokens: List[str]) -> Dict[int, float]:
        """
        Calculates BM25 scores for all matching documents given query tokens.
        Returns mapping: doc_index -> BM25 score.
        """
        scores: Dict[int, float] = {}
        if not query_tokens or self.num_docs == 0:
            return scores

        for term in query_tokens:
            if term not in self.inverted_index:
                continue
            term_idf = self.get_term_idf(term)
            if term_idf <= 0.0:
                continue

            postings = self.inverted_index[term]
            for doc_idx, tf in postings:
                dl = self.doc_lens[doc_idx]
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / self.avgdl))
                tf_norm = (tf * (self.k1 + 1.0)) / denom if denom > 0 else 0.0
                term_score = term_idf * tf_norm
                scores[doc_idx] = scores.get(doc_idx, 0.0) + term_score

        return scores


class FieldAwareBM25Index:
    """
    Field-aware BM25 search index for research papers.
    Indexes Title, Keywords, and Abstract separately, applying configurable field weights
    and exact phrase matching boosts.
    """
    def __init__(
        self,
        papers: List[Paper],
        weight_title: float = WEIGHT_TITLE,
        weight_keywords: float = WEIGHT_KEYWORDS,
        weight_abstract: float = WEIGHT_ABSTRACT,
        weight_phrase: float = WEIGHT_EXACT_QUERY_PHRASE,
        k1: float = BM25_K1,
        b: float = BM25_B
    ):
        self.papers = papers
        self.weight_title = weight_title
        self.weight_keywords = weight_keywords
        self.weight_abstract = weight_abstract
        self.weight_phrase = weight_phrase

        # Precompute normalized texts for phrase matching
        self.titles_norm = [normalize_text(p.title) for p in papers]
        self.keywords_norm = [normalize_text(p.keywords) for p in papers]
        self.abstracts_norm = [normalize_text(p.abstract) for p in papers]

        # Tokenize fields for BM25
        tokenized_titles = [normalize_text(p.title).split() for p in papers]
        tokenized_keywords = [normalize_text(p.keywords).split() for p in papers]
        tokenized_abstracts = [normalize_text(p.abstract).split() for p in papers]

        # Build field BM25 indices
        self.title_index = SingleFieldBM25(tokenized_titles, k1=k1, b=b)
        self.keywords_index = SingleFieldBM25(tokenized_keywords, k1=k1, b=b)
        self.abstract_index = SingleFieldBM25(tokenized_abstracts, k1=k1, b=b)

    def search(
        self,
        query: Union[ResearchInput, str],
        top_k: int = 5
    ) -> List[PaperSearchResult]:
        if top_k < 1:
            raise ValueError("top_k must be at least 1")

        search_text = query.text if isinstance(query, ResearchInput) else query
        raw_query_norm = normalize_text(search_text)
        tokens = tokenize_query(search_text)

        if not tokens:
            return []

        # Retrieve scores per field
        title_scores = self.title_index.score_query(tokens)
        keyword_scores = self.keywords_index.score_query(tokens)
        abstract_scores = self.abstract_index.score_query(tokens)

        # Union of candidate doc indices
        candidate_indices = set(title_scores.keys()) | set(keyword_scores.keys()) | set(abstract_scores.keys())

        scored_candidates: List[Tuple[Paper, float]] = []

        for idx in candidate_indices:
            paper = self.papers[idx]
            score = (
                self.weight_title * title_scores.get(idx, 0.0) +
                self.weight_keywords * keyword_scores.get(idx, 0.0) +
                self.weight_abstract * abstract_scores.get(idx, 0.0)
            )

            # Exact phrase boost
            if raw_query_norm:
                if raw_query_norm in self.titles_norm[idx]:
                    score += self.weight_phrase * 2.0
                if raw_query_norm in self.keywords_norm[idx]:
                    score += self.weight_phrase * 1.5
                if raw_query_norm in self.abstracts_norm[idx]:
                    score += self.weight_phrase * 1.0

            if score > 0:
                scored_candidates.append((paper, round(score, 4)))

        # Deterministic sort: score descending, publication_year descending, paper.id ascending
        scored_candidates.sort(
            key=lambda item: (-item[1], -(item[0].publication_year or 0), item[0].id)
        )

        top_results = scored_candidates[:top_k]

        results: List[PaperSearchResult] = []
        for paper, score in top_results:
            snippet = generate_abstract_snippet(paper.abstract, tokens)
            result_item = PaperSearchResult(
                id=paper.id,
                source=paper.source,
                external_id=paper.external_id,
                title=paper.title,
                authors=paper.authors,
                abstract=paper.abstract,
                publication_year=paper.publication_year,
                venue=paper.venue,
                doi=paper.doi,
                url=paper.url,
                keywords=paper.keywords,
                created_at=paper.created_at,
                relevance_score=score,
                abstract_snippet=snippet
            )
            results.append(result_item)

        return results


# Module-level cache for the BM25 index across requests
_cached_bm25_index: Optional[FieldAwareBM25Index] = None
_cached_paper_ids: Optional[Tuple[int, ...]] = None

def invalidate_bm25_index() -> None:
    """Invalidates the cached BM25 index to force re-indexing on the next search."""
    global _cached_bm25_index, _cached_paper_ids
    _cached_bm25_index = None
    _cached_paper_ids = None

def get_or_build_bm25_index(papers: List[Paper]) -> FieldAwareBM25Index:
    """Retrieves cached BM25 index or builds a new one if paper set has changed."""
    global _cached_bm25_index, _cached_paper_ids
    current_ids = tuple(p.id for p in papers)
    if _cached_bm25_index is None or _cached_paper_ids != current_ids:
        _cached_bm25_index = FieldAwareBM25Index(papers)
        _cached_paper_ids = current_ids
    return _cached_bm25_index

def calculate_paper_score(paper: Paper, tokens: List[str], raw_query_norm: str) -> float:
    """
    Backwards-compatible helper to score a single paper against query tokens.
    """
    single_index = FieldAwareBM25Index([paper])
    res = single_index.search(" ".join(tokens), top_k=1)
    return res[0].relevance_score if res else 0.0

def execute_keyword_retrieval(
    papers: List[Paper],
    query: Union[ResearchInput, str],
    top_k: int = 5
) -> List[PaperSearchResult]:
    """
    Executes field-aware BM25 retrieval across paper records:
    Accepts either a ResearchInput object or a raw query string.
    1. Normalizes and tokenizes query text
    2. Scores documents using field-aware BM25 (Title, Keywords, Abstract)
    3. Preserves exact phrase matching boosts
    4. Deterministically ranks results
    5. Returns Top-K results with contextual abstract snippets
    """
    if not papers:
        return []
    index = get_or_build_bm25_index(papers)
    return index.search(query=query, top_k=top_k)
