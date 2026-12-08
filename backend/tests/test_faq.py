from app.faq import entries_for_label, load_faq
from app.labels import LABELS


def test_every_query_type_has_exactly_one_faq_entry():
    seen = {}
    for entry in load_faq():
        for label in entry["labels"]:
            assert label in LABELS, f"unknown label in faq.json: {label}"
            assert label not in seen, f"{label} is in both {seen.get(label)} and {entry['group']}"
            seen[label] = entry["group"]
    assert set(seen) == set(LABELS)


def test_faq_size_is_between_15_and_25_entries():
    assert 15 <= len(load_faq()) <= 25


def test_entries_for_label_returns_only_the_matching_group():
    entries = entries_for_label(load_faq(), "pin_blocked")
    assert [e["group"] for e in entries] == ["pin_and_passcode"]
