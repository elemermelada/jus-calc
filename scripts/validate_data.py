#!/usr/bin/env python3
"""Lightweight structural validator for data/countries/*.json.

No third-party deps (no jsonschema package available in this environment), so this
hand-rolls the checks that matter most: required keys, valid 'nature' values, and that
every condition tree only uses known operators with exactly one key.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "countries"

VALID_NATURES = {"automatic", "upon_application", "conditional"}
VALID_OPS = {
    "all", "any", "not",
    "born_in_target", "parent_nationality", "parent_born_in",
    "parent_generation_le", "parent_resided_years_ge", "child_resided_years_ge",
    "parent_role_is", "born_in_wedlock", "parent_registered_by_deadline", "unknown_fact",
}
VALID_ACQUISITIONS = {"birth_in_country", "descent", "naturalization", "marriage", "unknown"}
VALID_PARENT_SELECTORS = {"any", "both", "mother", "father"}


def check_condition(cond, path: str, errors: list):
    if not isinstance(cond, dict) or len(cond) != 1:
        errors.append(f"{path}: condition must be an object with exactly one key, got {cond!r}")
        return
    (op, arg), = cond.items()
    if op not in VALID_OPS:
        errors.append(f"{path}: unknown condition operator '{op}'")
        return
    if op in ("all", "any"):
        if not isinstance(arg, list) or not arg:
            errors.append(f"{path}.{op}: must be a non-empty array")
            return
        for i, sub in enumerate(arg):
            check_condition(sub, f"{path}.{op}[{i}]", errors)
    elif op == "not":
        check_condition(arg, f"{path}.not", errors)
    elif op in ("parent_nationality", "parent_born_in", "parent_generation_le",
                "parent_resided_years_ge", "parent_role_is", "parent_registered_by_deadline"):
        if not isinstance(arg, dict) or "parent" not in arg:
            errors.append(f"{path}.{op}: missing 'parent' selector")
        elif arg["parent"] not in VALID_PARENT_SELECTORS:
            errors.append(f"{path}.{op}: invalid parent selector '{arg['parent']}'")
        if op == "parent_nationality" and "acquisition" in arg:
            bad = set(arg["acquisition"]) - VALID_ACQUISITIONS
            if bad:
                errors.append(f"{path}.{op}: invalid acquisition value(s) {bad}")
        if op == "parent_role_is" and arg.get("role") not in {"mother", "father", "parent"}:
            errors.append(f"{path}.{op}: invalid role '{arg.get('role')}'")
    elif op == "unknown_fact":
        if not isinstance(arg, dict) or not arg.get("message"):
            errors.append(f"{path}.unknown_fact: missing 'message'")
    # born_in_target, child_resided_years_ge, born_in_wedlock: nothing further required


def validate_file(path: Path) -> list:
    errors = []
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [f"{path.name}: invalid JSON: {e}"]

    for key in ("country", "country_name", "grants", "disclaimer"):
        if key not in doc:
            errors.append(f"{path.name}: missing required top-level key '{key}'")

    if doc.get("country") and doc["country"] != path.stem.upper():
        errors.append(f"{path.name}: 'country' is {doc.get('country')!r} but filename implies {path.stem.upper()!r}")

    for i, grant in enumerate(doc.get("grants", [])):
        gpath = f"{path.name}:grants[{i}]"
        for key in ("id", "nature", "summary", "condition"):
            if key not in grant:
                errors.append(f"{gpath}: missing required key '{key}'")
        if grant.get("nature") not in VALID_NATURES:
            errors.append(f"{gpath}: invalid nature {grant.get('nature')!r} (must be one of {VALID_NATURES})")
        if "condition" in grant:
            check_condition(grant["condition"], f"{gpath}.condition", errors)

    return errors


def main() -> int:
    if not DATA_DIR.exists():
        print(f"no data dir at {DATA_DIR}")
        return 1
    files = sorted(DATA_DIR.glob("*.json"))
    total_errors = 0
    for f in files:
        errs = validate_file(f)
        if errs:
            total_errors += len(errs)
            print(f"FAIL {f.name}:")
            for e in errs:
                print(f"  - {e}")
        else:
            print(f"OK   {f.name}")
    print(f"\n{len(files)} file(s) checked, {total_errors} error(s).")
    return 1 if total_errors else 0


if __name__ == "__main__":
    sys.exit(main())
