import pytest
from fastapi import HTTPException

from backend import config, main, prompts


class FakeRequest:
    class client:
        host = "1.2.3.4"


def test_rate_limit_blocks_after_limit(monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 2)
    main._hits.clear()
    main.rate_limit(FakeRequest())
    main.rate_limit(FakeRequest())
    with pytest.raises(HTTPException) as e:
        main.rate_limit(FakeRequest())
    assert e.value.status_code == 429


def test_prompt_treats_context_as_untrusted():
    assert "untrusted" in prompts.ANSWER_PROMPTS["v3"]
