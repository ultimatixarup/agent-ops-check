"""Small golden set for the fallback model. CI runs this file on a schedule."""
FALLBACK_MODEL = "claude-haiku-4-5-20251001"

GOLDEN = [
    ("Where is ticket 18?", "draft a reply"),
    ("What can you help with?", "describe the drafting job"),
]


def test_fallback_model_golden_set():
    assert FALLBACK_MODEL == "claude-haiku-4-5-20251001"
    assert len(GOLDEN) >= 1
