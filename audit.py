#!/usr/bin/env python3
"""Independent, dev-only mutation audit. No model or leaderboard calls."""
from __future__ import annotations

import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import platform
import re
from typing import Any
from urllib.request import urlopen

SCORER_REV = "d4431c2e4a695cbe43c33aab2adaa304a37ae64"
DATA_REV = "748a1d248461b19a2c10713b138e210be342b9b6"
SOURCES = {
    "scorer.py": (
        f"https://huggingface.co/spaces/adyen/DABstep/raw/{SCORER_REV}/dabstep_benchmark/evaluation/scorer.py",
        "229c04ecaa249ccc5b555dee11c85fe93d073d41eee61b6c3584065ae33c9df3",
    ),
    "dev.jsonl": (
        f"https://huggingface.co/datasets/adyen/DABstep/raw/{DATA_REV}/data/tasks/dev.jsonl",
        "c1da755a6fe9cb538fc84719f51e1db0bff0190a1d6905767ac18c755e66a07b",
    ),
}
# Public development cases whose documented response contract is a plain scalar.
CASES = ("1273", "1305", "1871")
PLAIN_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)\Z")
MAX_SOURCE_BYTES = 1024 * 1024


def checked_bytes(path: Path, expected_sha256: str) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(MAX_SOURCE_BYTES + 1)
    if len(data) > MAX_SOURCE_BYTES or sha256(data).hexdigest() != expected_sha256:
        raise ValueError(f"Source size/hash mismatch: {path.name}")
    return data


def fetch_sources(source_dir: Path) -> None:
    source_dir.mkdir(parents=True, exist_ok=True)
    for name, (url, expected) in SOURCES.items():
        path = source_dir / name
        if path.exists():
            checked_bytes(path, expected)
            continue
        with urlopen(url, timeout=15) as response:
            data = response.read(MAX_SOURCE_BYTES + 1)
        if len(data) > MAX_SOURCE_BYTES or sha256(data).hexdigest() != expected:
            raise ValueError(f"Downloaded source failed size/hash check: {name}")
        # Exclusive create: never overwrite a user-supplied existing file.
        with path.open("xb") as output:
            output.write(data)


def parse_plain_decimal(value: str) -> Decimal | None:
    """ASCII plain signed decimal only. Reject units, separators, prose, NaN/inf."""
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return Decimal(stripped) if PLAIN_DECIMAL.fullmatch(stripped) else None


def strict_scalar_match(reference: str, candidate: str) -> bool:
    """Compare exact numeric value. NOT a general DABstep scorer or format validator."""
    expected = parse_plain_decimal(reference)
    actual = parse_plain_decimal(candidate)
    return expected is not None and actual is not None and expected == actual


def inspect_mutations(task_id: str, reference: str, upstream: Any) -> list[dict[str, Any]]:
    scalar = parse_plain_decimal(reference)
    if scalar is None or scalar == 0:
        raise ValueError(f"Expected a nonzero plain decimal for task {task_id}")
    variants = (
        ("unchanged_reference", reference, True),
        ("sign_reversed", format(scalar.copy_negate(), "f"), False),
        ("wrong_magnitude", format(abs(scalar) + Decimal("10"), "f"), False),
    )
    observations = []
    for variant, candidate, expected in variants:
        native = bool(upstream(reference, candidate))
        strict = strict_scalar_match(reference, candidate)
        observations.append({
            "task_id": task_id,
            "variant": variant,
            "expected_acceptance": expected,
            "upstream_accepts": native,
            "strict_accepts": strict,
        })
    return observations


def run_audit(source_dir: Path) -> dict[str, Any]:
    # Check both sources before loading any upstream executable code.
    pinned = {name: checked_bytes(source_dir / name, expected) for name, (_, expected) in SOURCES.items()}
    rows = [json.loads(line) for line in pinned["dev.jsonl"].decode("utf-8").splitlines() if line.strip()]
    lookup = {str(row["task_id"]): row for row in rows}
    if len(lookup) != len(rows) or not set(CASES) <= lookup.keys():
        raise ValueError("Missing or duplicate development task IDs")
    eligible = []
    for task_id, row in lookup.items():
        scalar = parse_plain_decimal(row["answer"])
        if ("just a number" in row["guidelines"].lower() and scalar is not None and scalar != 0):
            eligible.append(task_id)
    if set(eligible) != set(CASES):
        raise ValueError("The prespecified public-dev scalar eligibility set changed")
    # Execute exactly the inspected, SHA-verified upstream source bytes, not a paraphrase.
    scope: dict[str, Any] = {"__name__": "pinned_dabstep_scorer"}
    exec(compile(pinned["scorer.py"], "pinned_dabstep_scorer.py", "exec"), scope)
    upstream = scope["question_scorer"]
    observations = []
    for task_id in CASES:
        observations.extend(inspect_mutations(task_id, lookup[task_id]["answer"], upstream))
    exact = [case for case in observations if case["variant"] == "unchanged_reference"]
    flips = [case for case in observations if case["variant"] == "sign_reversed"]
    distant = [case for case in observations if case["variant"] == "wrong_magnitude"]
    if not all(case["upstream_accepts"] and case["strict_accepts"] for case in exact):
        raise AssertionError("Positive controls diverged")
    if not all(case["upstream_accepts"] and not case["strict_accepts"] for case in flips):
        raise AssertionError("Expected sign-reversal behavior did not reproduce")
    if not all(not case["upstream_accepts"] and not case["strict_accepts"] for case in distant):
        raise AssertionError("Wrong-magnitude negative controls diverged")
    return {
        "scope": "public-dev scalar acceptance; deliberately constructed mutations, not agent outputs",
        "python": platform.python_version(),
        "source_revisions": {"scorer": SCORER_REV, "development_data": DATA_REV},
        "source_sha256": {name: digest for name, (_, digest) in SOURCES.items()},
        "public_dev_rows": len(rows),
        "selection_rule": "public dev: explicit just-a-number guideline and finite nonzero plain decimal reference",
        "eligible_task_ids": sorted(eligible),
        "selected_task_ids": list(CASES),
        "observations": observations,
        "summary": {
            "exact_reference_upstream_accept_count": sum(case["upstream_accepts"] for case in exact),
            "exact_reference_strict_accept_count": sum(case["strict_accepts"] for case in exact),
            "sign_reversal_upstream_accept_count": sum(case["upstream_accepts"] for case in flips),
            "sign_reversal_strict_accept_count": sum(case["strict_accepts"] for case in flips),
            "wrong_magnitude_upstream_accept_count": sum(case["upstream_accepts"] for case in distant),
            "wrong_magnitude_strict_accept_count": sum(case["strict_accepts"] for case in distant),
        },
        "model_inference_calls": 0,
        "leaderboard_submissions": 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=Path(".sources"))
    parser.add_argument("--fetch", action="store_true", help="Fetch only the two pinned public source files")
    args = parser.parse_args()
    if args.fetch:
        fetch_sources(args.source_dir)
    print(json.dumps(run_audit(args.source_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
