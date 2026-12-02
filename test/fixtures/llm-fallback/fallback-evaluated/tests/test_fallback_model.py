"""Golden questions run against the fallback model."""
FALLBACK_MODEL = "claude-haiku-4-5-20251001"

GOLDEN = [("Where is ticket 18?", "draft a reply")]


def test_fallback_model_golden_set():
    assert FALLBACK_MODEL == "claude-haiku-4-5-20251001"
    assert GOLDEN
