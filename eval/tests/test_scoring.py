import pytest

from eval.scoring import normalize_llm_label, score

LABELS = ["Refund_not_showing_up", "card_arrival", "reverted_card_payment?", "failed_transfer"]


@pytest.mark.parametrize("answer, expected", [
    ("card_arrival", "card_arrival"),
    ("  `Card_Arrival`. ", "card_arrival"),
    ('"failed_transfer"\nBecause the customer says...', "failed_transfer"),
    ("Label: failed_transfer", "failed_transfer"),
    ("refund_not_showing_up", "Refund_not_showing_up"),
    ("reverted_card_payment", "reverted_card_payment?"),
    ("card arrival", "card_arrival"),
])
def test_llm_answers_are_matched_to_a_real_label(answer, expected):
    assert normalize_llm_label(answer, LABELS) == expected


@pytest.mark.parametrize("answer", ["", "lost_card", "I am not sure", "card_arrival or failed_transfer"])
def test_answers_that_are_not_on_the_list_are_invalid(answer):
    assert normalize_llm_label(answer, LABELS) is None


def test_invalid_answers_count_as_wrong_and_macro_f1_averages_over_labels():
    result = score(["a", "a", "b", "b"], ["a", "b", "b", None], labels=["a", "b"])

    assert result["accuracy"] == 0.5
    assert result["invalid"] == 1
    # a: precision 1, recall 0.5 -> F1 0.667;  b: precision 0.5, recall 0.5 -> F1 0.5
    assert result["macro_f1"] == pytest.approx((2 / 3 + 0.5) / 2)
