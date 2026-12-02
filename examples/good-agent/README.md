# Good example agent (fictional)
Maintainer: Jane Doe (example). Reviewed by: J. Doe on 2026-10-01.

The fallback model is `claude-haiku-4-5-20251001`, from a different provider family than the primary model. `tests/test_fallback_model.py` is a small golden set for that model. `.github/workflows/fallback-eval.yml` runs the set on a weekly schedule.
