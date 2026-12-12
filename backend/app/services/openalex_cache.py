import re
import time
import logging
import threading
from typing import Dict, Tuple, Optional
from app.schemas.openalex import LiveSearchResponse
from app.core.config import (
    OPENALEX_CACHE_TTL_SECONDS,
    OPENALEX_CACHE_MAX_ENTRIES,
)

logger = logging.getLogger(__name__)


def make_cache_key(query: str, limit: int) -> str:
    """
    Constructs a deterministic cache key from normalized query and limit.
    Never includes API keys, authorization tokens, or internal secrets.
    """
    # Normalize query: lowercase, collapse whitespace
    norm_query = re.sub(r"\s+", " ", query.lower()).strip()
    return f"{norm_query}:{limit}"


class OpenAlexInMemoryCache:
    """
    Thread-safe, bounded in-memory TTL cache for successful OpenAlex responses.
    Features:
    - Bounded maximum entries with LRU/oldest eviction.
    - Configurable time-to-live (TTL).
    - Thread-safe synchronization via reentrant lock.
    - Cache only valid, successful responses.
    - Zero external infrastructure dependencies.
    """

    def __init__(
        self,
        ttl_seconds: int = OPENALEX_CACHE_TTL_SECONDS,
        max_entries: int = OPENALEX_CACHE_MAX_ENTRIES,
    ):
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._entries: Dict[str, Tuple[float, LiveSearchResponse]] = {}
        self._lock = threading.RLock()
        self._hits = 0
        self._misses = 0

    def get(self, key: str) -> Optional[LiveSearchResponse]:
        """Retrieve a cached response if present and unexpired."""
        with self._lock:
            if key not in self._entries:
                self._misses += 1
                return None

            created_at, response = self._entries[key]
            if time.time() - created_at > self.ttl_seconds:
                # Entry has expired
                del self._entries[key]
                self._misses += 1
                return None

            self._hits += 1
            return response

    def set(self, key: str, response: LiveSearchResponse) -> None:
        """
        Store a successful response in the cache.
        Evicts oldest entry if capacity is exceeded.
        """
        if not response or not isinstance(response, LiveSearchResponse):
            return

        with self._lock:
            # If key already exists or at capacity, handle eviction
            if key not in self._entries and len(self._entries) >= self.max_entries:
                # Evict oldest entry based on creation timestamp
                oldest_key = min(self._entries.keys(), key=lambda k: self._entries[k][0])
                del self._entries[oldest_key]

            self._entries[key] = (time.time(), response)

    def clear(self) -> None:
        """Clear all cached entries and reset stats (useful for testing)."""
        with self._lock:
            self._entries.clear()
            self._hits = 0
            self._misses = 0

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def __bool__(self) -> bool:
        return True

    @property
    def stats(self) -> Dict[str, int]:
        with self._lock:
            return {
                "size": len(self._entries),
                "hits": self._hits,
                "misses": self._misses,
                "max_entries": self.max_entries,
                "ttl_seconds": self.ttl_seconds,
            }


# Singleton module instance
_openalex_cache_instance: Optional[OpenAlexInMemoryCache] = None
_cache_init_lock = threading.Lock()


def get_openalex_cache() -> OpenAlexInMemoryCache:
    """Retrieve global singleton OpenAlex in-memory cache."""
    global _openalex_cache_instance
    if _openalex_cache_instance is None:
        with _cache_init_lock:
            if _openalex_cache_instance is None:
                _openalex_cache_instance = OpenAlexInMemoryCache()
    return _openalex_cache_instance
