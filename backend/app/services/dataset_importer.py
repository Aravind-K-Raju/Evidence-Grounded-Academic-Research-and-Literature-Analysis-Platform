import json
from pathlib import Path
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.models.paper import Paper

def import_processed_corpus(
    processed_file_path: Path,
    db: Session,
    batch_size: int = 250
) -> Dict[str, Any]:
    """
    Reads processed JSONL corpus and performs idempotent batch insertion into MySQL database.
    Checks logical uniqueness on (source, external_id) to avoid creating duplicate records.
    """
    if not processed_file_path.exists():
        raise FileNotFoundError(f"Processed dataset file not found at: {processed_file_path}")

    # Load existing (source, external_id) pairs from database to ensure idempotency
    existing_pairs = set(
        db.query(Paper.source, Paper.external_id)
        .filter(Paper.source.isnot(None), Paper.external_id.isnot(None))
        .all()
    )

    records_read = 0
    records_inserted = 0
    records_skipped = 0
    records_failed = 0

    batch: List[Paper] = []

    with open(processed_file_path, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue

            records_read += 1
            try:
                data = json.loads(line)
            except Exception:
                records_failed += 1
                continue

            source = data.get("source", "arXiv")
            external_id = data.get("external_id")
            title = data.get("title")
            abstract = data.get("abstract")

            if not external_id or not title or not abstract:
                records_failed += 1
                continue

            # Check if record already exists in database
            if (source, external_id) in existing_pairs:
                records_skipped += 1
                continue

            paper = Paper(
                source=source,
                external_id=external_id,
                title=title,
                authors=data.get("authors") or "",
                abstract=abstract,
                publication_year=data.get("publication_year"),
                venue=data.get("venue"),
                doi=data.get("doi"),
                url=data.get("url"),
                keywords=data.get("keywords") or ""
            )

            batch.append(paper)
            existing_pairs.add((source, external_id))

            if len(batch) >= batch_size:
                try:
                    db.add_all(batch)
                    db.commit()
                    records_inserted += len(batch)
                    batch.clear()
                except Exception as e:
                    db.rollback()
                    # Fallback single insertion on batch failure
                    for item in batch:
                        try:
                            db.add(item)
                            db.commit()
                            records_inserted += 1
                        except Exception:
                            db.rollback()
                            records_failed += 1
                    batch.clear()

        # Flush remaining records
        if batch:
            try:
                db.add_all(batch)
                db.commit()
                records_inserted += len(batch)
                batch.clear()
            except Exception:
                db.rollback()
                for item in batch:
                    try:
                        db.add(item)
                        db.commit()
                        records_inserted += 1
                    except Exception:
                        db.rollback()
                        records_failed += 1
                batch.clear()

    total_in_db = db.query(Paper).count()

    return {
        "records_read": records_read,
        "records_inserted": records_inserted,
        "records_skipped": records_skipped,
        "records_failed": records_failed,
        "total_papers_in_db": total_in_db
    }

def remove_demo_records(db: Session) -> int:
    """
    Explicit, safe cleanup function to remove artificial/demo fixture records
    (e.g., records with example.org URLs or null external_id).
    """
    demo_papers = db.query(Paper).filter(
        or_(
            Paper.external_id.is_(None),
            Paper.url.like("%example.org%"),
            Paper.source.is_(None)
        )
    ).all()

    count = len(demo_papers)
    for paper in demo_papers:
        db.delete(paper)

    if count > 0:
        db.commit()

    return count
