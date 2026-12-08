"""Scoring rules shared by the evaluation: matching LLM answers to labels,
accuracy and macro F1. Standard library only."""

import re


def _key(text: str) -> str:
    return re.sub(r"[\s\-]+", "_", text.strip().lower()).replace("?", "")


def normalize_llm_label(answer: str, labels: list[str]) -> str | None:
    """Turn the LLM's free-text answer into one of the labels, or None.

    Accepts small formatting differences (case, quotes, a 'Label:' prefix,
    spaces instead of underscores, a missing '?'). Anything else, including
    a label that is not on the list, returns None and is scored as wrong.
    """
    lines = [line for line in answer.strip().splitlines() if line.strip()]
    if not lines:
        return None
    first = re.sub(r"^\s*(label|answer|query type)\s*:\s*", "", lines[0], flags=re.IGNORECASE)
    first = first.strip().strip("`'\"*.,").strip()
    lookup = {_key(label): label for label in labels}
    return lookup.get(_key(first))


def score(y_true: list[str], y_pred: list[str | None], labels: list[str]) -> dict:
    """Accuracy and macro F1 (the plain average of per-label F1 over `labels`).

    A None prediction (invalid LLM answer) counts as wrong for accuracy and as a
    missed example (false negative) for its true label.
    """
    correct = sum(t == p for t, p in zip(y_true, y_pred))
    f1s = []
    for label in labels:
        tp = sum(t == label and p == label for t, p in zip(y_true, y_pred))
        fp = sum(t != label and p == label for t, p in zip(y_true, y_pred))
        fn = sum(t == label and p != label for t, p in zip(y_true, y_pred))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    return {
        "accuracy": correct / len(y_true),
        "macro_f1": sum(f1s) / len(f1s),
        "invalid": sum(p is None for p in y_pred),
    }
