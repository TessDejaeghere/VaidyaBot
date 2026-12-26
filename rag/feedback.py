"""Relevantie-feedback (👍/👎) van de onderzoeker — trainingsdata voor latere reranker-tuning."""
import json
from datetime import datetime, timezone

from .paths import FEEDBACK as FEEDBACK_PATH

QUERY_VECS_PATH = FEEDBACK_PATH.parent / "query_vecs.json"


def load_feedback() -> list[dict]:
    if not FEEDBACK_PATH.exists():
        return []
    with FEEDBACK_PATH.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_query_vecs() -> dict:
    if QUERY_VECS_PATH.exists():
        return json.loads(QUERY_VECS_PATH.read_text(encoding="utf-8"))
    return {}


def save_query_vecs(cache: dict) -> None:
    QUERY_VECS_PATH.parent.mkdir(parents=True, exist_ok=True)
    QUERY_VECS_PATH.write_text(json.dumps(cache), encoding="utf-8")


def save_feedback(chunk_id: str, query: str, relevant: bool,
                  confidence: float | None = None, rank: int | None = None) -> None:
    FEEDBACK_PATH.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "query": query,
        "id": chunk_id,
        "relevant": bool(relevant),
        "confidence": confidence,
        "rank": rank,
        "corpus": "etexts",
    }
    with FEEDBACK_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
