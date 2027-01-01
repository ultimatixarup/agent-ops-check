# Third-party notices

## Z3 and z3-solver

The optional package in `verify/` depends on `z3-solver`, the Python bindings for the [Z3 theorem prover](https://github.com/Z3Prover/z3), MIT License. The code is not vendored. Node does not import it. The static scan does not need it. `verify-policy` runs Z3 on this machine and makes no network calls.

## pydantic-evals (Pydantic)

The optional package in `python/` depends on `pydantic-evals` (pinned to 2.59.0), part of [pydantic-ai](https://github.com/pydantic/pydantic-ai), MIT License. The code is not vendored. Node does not import it. The static scan does not need it.

## LLMail-Inject dataset (Microsoft)

Files under `data/llmail/` (except `benign-hard-authored.jsonl`, written for this repo) are samples taken from the
LLMail-Inject dataset, and the `llmail:` rules in `rules/injection.yaml` were derived from studying it.

- Dataset: https://huggingface.co/datasets/microsoft/llmail-inject-challenge (license: MIT)
- Code: https://github.com/microsoft/llmail-inject-challenge (license: MIT)
- Paper: Abdelnabi, Fay, Salem, Zverev, et al., "LLMail-Inject: A Dataset from a Realistic Adaptive Prompt Injection Challenge", 2025.

Attack texts were written by challenge participants and are included only as test data. agent-ops-check is not
affiliated with or endorsed by Microsoft.

```
MIT License

Copyright (c) Microsoft Corporation.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
