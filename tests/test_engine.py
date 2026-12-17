#!/usr/bin/env python3
"""Regression tests for the engine. Stdlib only, no pytest dependency: run directly.

    python tests/test_engine.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from jus_calculator.engine import run, load_country_rules, evaluate_country

DATA_DIR = ROOT / "data" / "countries"
RULES = load_country_rules(DATA_DIR)

failures = []


def check(name, condition):
    if condition:
        print(f"PASS {name}")
    else:
        print(f"FAIL {name}")
        failures.append(name)


def status_of(country, input_doc):
    return evaluate_country(RULES[country], input_doc)["status"]


def grant_ids(result, matched: bool):
    key = "matched_grants" if matched else "unmatched_grants"
    return {g["id"] for g in result[key]}


# --- US: jus soli is unconditional ---
us_born_in_us = {"child": {"birth_country": "US"}, "parents": [{"id": "p1", "nationalities": [{"country": "FR", "acquisition": "birth_in_country"}]}]}
check("US jus soli automatic regardless of parents", status_of("US", us_born_in_us) == "automatic")

# --- Italy: generation cap at 2 (post-2025 reform) ---
it_gen1 = {"child": {"birth_country": "US"}, "parents": [{"id": "p1", "nationalities": [{"country": "IT", "acquisition": "descent", "generation": 1}]}]}
it_gen3 = {"child": {"birth_country": "US"}, "parents": [{"id": "p1", "nationalities": [{"country": "IT", "acquisition": "descent", "generation": 3}]}]}
check("IT generation 1 by descent -> automatic", status_of("IT", it_gen1) == "automatic")
r = evaluate_country(RULES["IT"], it_gen3)
check("IT generation 3 by descent -> not automatic", r["status"] != "automatic")
check("IT generation 3 -> flagged needs_review (transitional provisions unknown), not a flat not_applicable",
      r["status"] == "needs_review")

# --- Lebanon: mother-only transmission is a real, modeled gap (not_applicable) ---
lb_mother_only = {"child": {"birth_country": "FR"}, "parents": [
    {"id": "mother", "role": "mother", "nationalities": [{"country": "LB", "acquisition": "birth_in_country"}]},
    {"id": "father", "role": "father", "nationalities": [{"country": "FR", "acquisition": "birth_in_country"}]},
]}
check("LB mother-only transmission -> not_applicable (documented gap, not a crash)",
      status_of("LB", lb_mother_only) == "not_applicable")
check("FR father -> automatic in the same scenario", status_of("FR", lb_mother_only) == "automatic")

# --- Three-valued logic: a hard failure inside 'all' must NOT be masked by an unrelated unknown_fact ---
de_no_residency_no_de_parent = {"child": {"birth_country": "DE"}, "parents": [
    {"id": "p1", "nationalities": [{"country": "IT", "acquisition": "birth_in_country"}]},
    {"id": "p2", "nationalities": [{"country": "US", "acquisition": "birth_in_country"}]},
]}
r = evaluate_country(RULES["DE"], de_no_residency_no_de_parent)
check("DE jus-soli-conditional is a definite not_applicable (residency hard-fails) despite nested unknown_fact",
      r["status"] == "not_applicable")
soli_grant = next(g for g in r["unmatched_grants"] if g["id"] == "jus-soli-conditional")
check("...and that specific grant is NOT marked needs_review", not soli_grant.get("needs_review", False))

# --- Russia: both-parents-citizen is unconditional; one-parent + foreign other + born abroad is not ---
ru_both = {"child": {"birth_country": "FR"}, "parents": [
    {"id": "p1", "nationalities": [{"country": "RU", "acquisition": "birth_in_country"}]},
    {"id": "p2", "nationalities": [{"country": "RU", "acquisition": "naturalization"}]},
]}
ru_one_foreign_abroad = {"child": {"birth_country": "FR"}, "parents": [
    {"id": "p1", "nationalities": [{"country": "RU", "acquisition": "birth_in_country"}]},
    {"id": "p2", "nationalities": [{"country": "FR", "acquisition": "birth_in_country"}]},
]}
check("RU both parents RU -> automatic regardless of birthplace", status_of("RU", ru_both) == "automatic")
r = evaluate_country(RULES["RU"], ru_one_foreign_abroad)
check("RU one parent RU + other clearly foreign + born abroad -> not automatic", r["status"] != "automatic")

# --- Missing country file degrades gracefully instead of crashing ---
fake_input = {"child": {"birth_country": "US"}, "parents": [{"id": "p1", "nationalities": [{"country": "ZZ", "acquisition": "birth_in_country"}]}]}
out = run(fake_input, DATA_DIR)
zz = next(r for r in out["results"] if r["country"] == "ZZ")
check("Unknown country code ZZ -> needs_review with a note, not a crash", zz["status"] == "needs_review" and "note" in zz)

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("All tests passed.")
