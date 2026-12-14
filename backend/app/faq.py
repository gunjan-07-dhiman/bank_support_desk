"""The bank's FAQ: loaded from data/faq.json into the faq_entries table."""

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import FaqEntry

FAQ_PATH = Path(__file__).resolve().parent.parent / "data" / "faq.json"


def load_faq(path: Path = FAQ_PATH) -> list[dict]:
    return json.loads(path.read_text())


def entries_for_label(faq: list[dict], label: str) -> list[dict]:
    """Only the FAQ entries for this query type go to the LLM, not the whole FAQ."""
    return [e for e in faq if label in e["labels"]]


def seed_faq(session: Session) -> None:
    """Fill or refresh faq_entries from faq.json (runs at start-up)."""
    existing = {e.group_name: e for e in session.scalars(select(FaqEntry))}
    for item in load_faq():
        row = existing.get(item["group"]) or FaqEntry(group_name=item["group"])
        row.labels = ",".join(item["labels"])
        row.question = item["question"]
        row.answer = item["answer"]
        session.add(row)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()  # another Lambda seeded the same rows at the same moment


def faq_from_db(session: Session) -> list[dict]:
    return [
        {"group": e.group_name, "labels": e.labels.split(","), "question": e.question, "answer": e.answer}
        for e in session.scalars(select(FaqEntry))
    ]
