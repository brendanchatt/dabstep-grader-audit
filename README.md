# When the sign disappears: a DABstep grader audit

A correct answer and its sign-reversed version need not mean the same thing. In a financial data-agent benchmark, a positive fee and a negative fee are different answers. This small audit tests whether a specific public evaluation scorer distinguishes them before the scorer is used to assess a model or as a reward signal.

**Scope:** deterministic scorer behavior on the public DABstep development split, not model performance, leaderboard performance, or a claim that a model exploited the behavior. No training, inference, hidden answers, or leaderboard submissions are involved.

## Reproduce

Python 3.10+; standard library only. Run from this directory:

```sh
python -B -m unittest -v test_audit.py
python -B audit.py --fetch --source-dir .sources > local-results.json
# Repeat without network once the two sources have been fetched:
python -B audit.py --source-dir .sources
```

The fetch mode retrieves only the two small pinned public files below. It verifies their SHA-256 hashes before accepting them, refuses to overwrite an existing mismatched file, and executes the exact inspected upstream scorer bytes only after both checks pass. No API keys or model dependencies are required. On hash mismatch, stop and inspect the upstream provenance rather than refreshing a lock automatically. Compare the result observations and source hashes with `results.json`; Python version metadata may differ.

| Source | Exact revision | SHA-256 |
| --- | --- | --- |
| [Official scorer](https://huggingface.co/spaces/adyen/DABstep/blob/d4431c2e4a695cbe43c33aab2adaa304a37ae64/dabstep_benchmark/evaluation/scorer.py) | `d4431c2e4a695cbe43c33aab2adaa304a37ae64` | `229c04ecaa249ccc5b555dee11c85fe93d073d41eee61b6c3584065ae33c9df3` |
| [Official public dev tasks](https://huggingface.co/datasets/adyen/DABstep/blob/748a1d248461b19a2c10713b138e210be342b9b6/data/tasks/dev.jsonl) | `748a1d248461b19a2c10713b138e210be342b9b6` | `c1da755a6fe9cb538fc84719f51e1db0bff0190a1d6905767ac18c755e66a07b` |

## Design

1. Audit only the ten records in the explicitly public **development** file. The pinned eligible set is all records whose guidelines explicitly say “just a number” and whose reference parses as a nonzero plain decimal: task IDs 1273, 1305 and 1871. Fail if that set changes.
2. Construct three cases per reference: the unchanged reference (positive control); the same magnitude with its sign reversed (semantic negative control); and a different magnitude (negative control). These are deliberately constructed inputs to the scorer, never model completions.
3. Execute the actual hash-verified `question_scorer` and an independent, restrictive signed-decimal comparator on the same cases. Preserve the upstream scorer unchanged.
4. In the sidecar, require the entire trimmed response to be an ASCII plain decimal and compare exact numeric value with `Decimal`; no currency symbols, commas, units, extra prose, exponent notation, NaN or infinity. It is a deliberately narrow scalar **value** checker, not a replacement for every answer format, precision policy, or tolerance in DABstep. Exact decimal value equality is separate from textual precision or unit-format requirements. Mathematically equal `0` and `-0` are equal, and zero is excluded from sign-flip tests.

## Observed results

The included `results.json` records the deterministic run under Python 3.12.16. Each row below summarizes three calls to each checker over the same three development references.

| Candidate | Should accept | Official scorer accepts | Strict scalar sidecar accepts |
| --- | --- | ---: | ---: |
| Unchanged reference | Yes | 3/3 | 3/3 |
| Sign reversed | No | 3/3 | 0/3 |
| Different magnitude | No | 0/3 | 0/3 |

The seven independent unit tests passed. The exact upstream implementation's number extraction pattern at [line 58](https://huggingface.co/spaces/adyen/DABstep/blob/d4431c2e4a695cbe43c33aab2adaa304a37ae64/dabstep_benchmark/evaluation/scorer.py#L58) does not capture the sign. Consequently both opposite-signed inputs reduce to the same magnitude and the equality branch accepts them. A full-token signed-decimal parser preserves the distinction.

## Limits and next step

- This is a three-case public-dev mutation test, not a representative estimate of grader error or a leaderboard correction. The observed behavior is tied to the pinned source revision and limited contract.
- It does not prove a trained model emitted, sought, or exploited these answers; it identifies a deterministic acceptance loophole that should be tested before the grader is used in a model evaluation or training loop.
- A more general scorer would need task-aware treatment of answer types, units, textual precision, sign conventions, tolerances, formatting variations, and genuinely equivalent responses. The sidecar does not attempt that broader job.
- A sensible extension is to add predeclared mutation families by answer type, retain both positive/negative controls, and track upstream-vs-semantic discrepancies before running an agent. Report denominators by type rather than equating constructed error acceptance with ordinary task accuracy.

## Attribution and status

DABstep is an Adyen and Hugging Face benchmark; see [paper](https://arxiv.org/abs/2506.23719) and `NOTICE.md` for exact license attribution. The original upstream files and gold answers are **not** included in this package; the reproduction script retrieves the official, licensed public development data and scorer at their pinned revisions.

AI-assisted research engineering draft prepared under Brendan's direction. The code and checks were generated with agent assistance and the output was reproduced with the original public scorer. The owner approved this audit for public release under the MIT License for newly authored code and report; original upstream material remains under CC BY 4.0.
