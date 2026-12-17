"""Core evaluation: given an input document, determine nationality status per candidate country."""
from __future__ import annotations

import json
from pathlib import Path

from .conditions import Context, evaluate

TOP_DISCLAIMER = (
    "NOT LEGAL ADVICE. This is a best-effort, non-authoritative summary of nationality-at-birth "
    "rules, generated for a personal tool. Nationality law is full of exceptions, amendments and "
    "administrative discretion that a generic model cannot fully capture. Verify any real case "
    "with the relevant country's consulate, embassy, or a qualified immigration lawyer before "
    "relying on this output."
)

NATURE_RANK = {"automatic": 3, "upon_application": 2, "conditional": 1}
STATUS_RANK = {
    "automatic": 4,
    "upon_application": 3,
    "conditional": 2,
    "needs_review": 1,
    "not_applicable": 0,
}


def load_country_rules(data_dir: Path) -> dict:
    """Load every *.json file in data_dir into {country_code: rule_dict}."""
    rules = {}
    for path in sorted(data_dir.glob("*.json")):
        with path.open("r", encoding="utf-8") as f:
            doc = json.load(f)
        code = doc["country"]
        rules[code] = doc
    return rules


def candidate_countries(input_doc: dict) -> list:
    codes = set()
    codes.add(input_doc["child"]["birth_country"])
    for parent in input_doc.get("parents", []):
        for nat in parent.get("nationalities", []):
            codes.add(nat["country"])
    return sorted(codes)


def evaluate_country(rule_doc: dict, input_doc: dict) -> dict:
    target = rule_doc["country"]
    ctx = Context(input_doc, target)

    matched_grants = []
    unmatched_grants = []
    any_needs_review = False

    for grant in rule_doc.get("grants", []):
        result = evaluate(grant["condition"], ctx)
        entry = {
            "id": grant["id"],
            "nature": grant["nature"],
            "summary": grant["summary"],
            "matched": result.matched,
        }
        if grant.get("legal_basis"):
            entry["legal_basis"] = grant["legal_basis"]
        if result.matched:
            matched_grants.append(entry)
        else:
            entry["reasons_failed"] = result.reasons_failed
            if result.needs_review:
                entry["needs_review"] = True
                any_needs_review = True
            unmatched_grants.append(entry)

    if matched_grants:
        best = max(matched_grants, key=lambda g: NATURE_RANK[g["nature"]])
        status = best["nature"]
    elif any_needs_review:
        status = "needs_review"
    else:
        status = "not_applicable"

    return {
        "country": target,
        "country_name": rule_doc.get("country_name", target),
        "status": status,
        "matched_grants": matched_grants,
        "unmatched_grants": unmatched_grants,
        "data_quality": "reviewed" if rule_doc.get("last_reviewed") else "unreviewed",
    }


def run(input_doc: dict, data_dir: Path) -> dict:
    all_rules = load_country_rules(data_dir)
    candidates = candidate_countries(input_doc)

    results = []
    for code in candidates:
        rule_doc = all_rules.get(code)
        if rule_doc is None:
            results.append({
                "country": code,
                "country_name": code,
                "status": "needs_review",
                "matched_grants": [],
                "unmatched_grants": [],
                "data_quality": "unreviewed",
                "note": f"No rule file for {code} yet in data/countries/. Add one to get a real answer.",
            })
            continue
        results.append(evaluate_country(rule_doc, input_doc))

    results.sort(key=lambda r: (-STATUS_RANK.get(r["status"], 0), r["country"]))

    return {
        "disclaimer": TOP_DISCLAIMER,
        "candidate_countries": candidates,
        "results": results,
    }
