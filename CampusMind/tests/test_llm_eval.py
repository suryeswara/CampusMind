from scripts.evaluate_llm import (
    answer_correctness,
    exact_match,
    is_abstention,
    score_grounding_and_citations,
    stratified_sample,
    strip_thinking_and_citations,
    token_f1,
)


def test_strip_thinking_and_citations():
    raw = "<think>reasoning here</think>Students need 75% attendance [1]."
    assert strip_thinking_and_citations(raw) == "Students need 75% attendance ."


def test_exact_match_f1_and_correctness():
    gold = "Students must maintain at least 75% attendance."
    pred = "Students must maintain at least 75% attendance [1]."
    assert exact_match(pred, gold) == 1.0
    assert token_f1(pred, gold) == 1.0
    assert answer_correctness(pred, gold) == 1.0


def test_abstention_detection():
    assert is_abstention("Not found in the documents.") is True
    assert is_abstention("Students need 75% attendance [1].") is False


def test_grounding_and_citation_metrics():
    blocks = ["Minimum attendance is 75 percent for all courses."]
    pred = "Minimum attendance is 75 percent [1]."
    m = score_grounding_and_citations(pred, blocks, {1})
    assert m["faithfulness"] == 1.0
    assert m["citation_precision"] == 1.0
    assert m["citation_recall"] == 1.0
    assert m["unsupported_claim"] == 0.0

    bad = "Minimum attendance is 90 percent [2]."
    m_bad = score_grounding_and_citations(bad, blocks, {1})
    assert m_bad["faithfulness"] == 0.0
    assert m_bad["citation_precision"] == 0.0
    assert m_bad["unsupported_claim"] == 1.0


def test_stratified_sample_preserves_unanswerable():
    items = [{"qa_id": f"a{i}", "answerability": "answerable"} for i in range(90)]
    items += [{"qa_id": f"u{i}", "answerability": "unanswerable"} for i in range(10)]
    sample = stratified_sample(items, limit=20, seed=42)
    assert len(sample) == 20
    assert any(x["answerability"] == "unanswerable" for x in sample)
