"""Evaluator for the country-rule condition DSL (see schema/country-rule.schema.json)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class EvalResult:
    matched: bool
    reasons_failed: list = field(default_factory=list)
    needs_review: bool = False

    @staticmethod
    def ok() -> "EvalResult":
        return EvalResult(True)

    @staticmethod
    def fail(reason: str) -> "EvalResult":
        return EvalResult(False, [reason])

    @staticmethod
    def review(reason: str) -> "EvalResult":
        return EvalResult(False, [reason], needs_review=True)


class Context:
    """Wraps one evaluation of a single candidate ('target') country against the input."""

    def __init__(self, input_doc: dict, target_country: str):
        self.input = input_doc
        self.target = target_country
        self.child = input_doc.get("child", {})
        self.parents = input_doc.get("parents", [])

    def resolve_country(self, country: str | None) -> str:
        if country is None or country == "$target":
            return self.target
        return country

    def select_parents(self, selector: str) -> list:
        if selector == "any" or selector == "both":
            return list(self.parents)
        return [p for p in self.parents if p.get("role") == selector]


def _parent_label(p: dict) -> str:
    return p.get("role") or p.get("id") or "a parent"


def evaluate(cond: dict, ctx: Context) -> EvalResult:
    if len(cond) != 1:
        raise ValueError(f"condition must have exactly one key, got {list(cond.keys())}")
    (op, arg), = cond.items()

    if op == "all":
        # Three-valued AND: a definite (hard) failure of any one conjunct makes the
        # whole conjunction definitely false, regardless of whether other conjuncts
        # are merely "unknown" (unknown_fact). Only if there is no hard failure, but
        # at least one unknown, is the overall result "needs review".
        results = [evaluate(sub, ctx) for sub in arg]
        if all(r.matched for r in results):
            return EvalResult.ok()
        hard_fails = [r for r in results if not r.matched and not r.needs_review]
        if hard_fails:
            reasons = [reason for r in hard_fails for reason in r.reasons_failed]
            return EvalResult(False, reasons, needs_review=False)
        unknowns = [r for r in results if not r.matched]
        reasons = [reason for r in unknowns for reason in r.reasons_failed]
        return EvalResult(False, reasons, needs_review=True)

    if op == "any":
        # Three-valued OR: true if any conjunct is true; false only if every one is a
        # hard failure; otherwise (no true, but some unknown) the result is "unknown".
        results = [evaluate(sub, ctx) for sub in arg]
        if any(r.matched for r in results):
            return EvalResult.ok()
        unknowns = [r for r in results if r.needs_review]
        if unknowns:
            reasons = [reason for r in unknowns for reason in r.reasons_failed]
            return EvalResult(False, reasons, needs_review=True)
        reasons = [reason for r in results for reason in r.reasons_failed]
        return EvalResult(False, reasons, needs_review=False)

    if op == "not":
        r = evaluate(arg, ctx)
        if r.matched:
            return EvalResult.fail("excluded condition was met")
        if r.needs_review:
            return EvalResult.review("a sub-condition could not be fully determined")
        return EvalResult.ok()

    if op == "born_in_target":
        if ctx.child.get("birth_country") == ctx.target:
            return EvalResult.ok()
        return EvalResult.fail(f"child was not born in {ctx.target}")

    if op == "parent_nationality":
        selector = arg["parent"]
        country = ctx.resolve_country(arg.get("country"))
        acquisitions = arg.get("acquisition")
        not_renounced = arg.get("not_renounced", True)
        parents = ctx.select_parents(selector)
        if not parents:
            return EvalResult.fail(f"no parent with role '{selector}' given in input")

        def parent_qualifies(p: dict) -> bool:
            for nat in p.get("nationalities", []):
                if nat.get("country") != country:
                    continue
                if acquisitions and nat.get("acquisition") not in acquisitions:
                    continue
                if not_renounced and nat.get("renounced", False):
                    continue
                return True
            return False

        if selector == "both":
            missing = [_parent_label(p) for p in parents if not parent_qualifies(p)]
            if missing:
                return EvalResult.fail(f"{', '.join(missing)} does not hold {country} nationality (as required)")
            return EvalResult.ok()
        else:
            if any(parent_qualifies(p) for p in parents):
                return EvalResult.ok()
            labels = ", ".join(_parent_label(p) for p in parents)
            return EvalResult.fail(f"neither {labels} holds qualifying {country} nationality")

    if op == "parent_born_in":
        selector = arg["parent"]
        country = ctx.resolve_country(arg.get("country"))
        parents = ctx.select_parents(selector)
        if not parents:
            return EvalResult.fail(f"no parent with role '{selector}' given in input")
        if selector == "both":
            missing = [_parent_label(p) for p in parents if p.get("born_in") != country]
            if missing:
                return EvalResult.fail(f"{', '.join(missing)} was not born in {country}")
            return EvalResult.ok()
        if any(p.get("born_in") == country for p in parents):
            return EvalResult.ok()
        return EvalResult.fail(f"no selected parent was born in {country}")

    if op == "parent_generation_le":
        selector = arg["parent"]
        country = ctx.resolve_country(arg.get("country"))
        max_gen = arg["max"]
        parents = ctx.select_parents(selector)
        if not parents:
            return EvalResult.fail(f"no parent with role '{selector}' given in input")

        def gen_ok(p: dict) -> bool:
            for nat in p.get("nationalities", []):
                if nat.get("country") != country:
                    continue
                if nat.get("acquisition") == "descent":
                    gen = nat.get("generation")
                    if gen is None:
                        return False
                    return gen <= max_gen
                if nat.get("acquisition") in ("birth_in_country", "naturalization", "marriage"):
                    return True
            return False

        if selector == "both":
            bad = [_parent_label(p) for p in parents if not gen_ok(p)]
            if bad:
                return EvalResult.fail(
                    f"{', '.join(bad)} is more than {max_gen} generation(s) removed by descent from {country} "
                    "(or generation not specified)"
                )
            return EvalResult.ok()
        if any(gen_ok(p) for p in parents):
            return EvalResult.ok()
        return EvalResult.fail(
            f"no selected parent is within {max_gen} generation(s) by descent from {country} "
            "(or generation not specified in input)"
        )

    if op == "parent_resided_years_ge":
        selector = arg["parent"]
        country = ctx.resolve_country(arg.get("country"))
        years_needed = arg["years"]
        parents = ctx.select_parents(selector)
        if not parents:
            return EvalResult.fail(f"no parent with role '{selector}' given in input")

        def residency_years(p: dict) -> float:
            total = 0.0
            for r in p.get("residency", []):
                if r.get("country") == country:
                    total = max(total, r.get("years", 0))
            return total

        if selector == "both":
            bad = [_parent_label(p) for p in parents if residency_years(p) < years_needed]
            if bad:
                return EvalResult.fail(
                    f"{', '.join(bad)} has not resided in {country} for at least {years_needed} year(s)"
                )
            return EvalResult.ok()
        if any(residency_years(p) >= years_needed for p in parents):
            return EvalResult.ok()
        return EvalResult.fail(f"no selected parent has {years_needed}+ year(s) residency in {country}")

    if op == "child_resided_years_ge":
        country = ctx.resolve_country(arg.get("country"))
        years_needed = arg["years"]
        total = 0.0
        for r in ctx.child.get("residency", []):
            if r.get("country") == country:
                total = max(total, r.get("years", 0))
        if total >= years_needed:
            return EvalResult.ok()
        return EvalResult.fail(f"child has not (yet) resided in {country} for {years_needed} year(s)")

    if op == "parent_role_is":
        selector = arg["parent"]
        role = arg["role"]
        parents = ctx.select_parents(selector)
        if any(p.get("role") == role for p in parents):
            return EvalResult.ok()
        return EvalResult.fail(f"no parent has role '{role}'")

    if op == "born_in_wedlock":
        expected = arg.get("equals", True)
        actual = ctx.child.get("born_in_wedlock")
        if actual is None:
            return EvalResult.review("marital status of parents at birth was not provided")
        if actual == expected:
            return EvalResult.ok()
        return EvalResult.fail(f"child was {'not ' if expected else ''}born in wedlock")

    if op == "parent_registered_by_deadline":
        selector = arg["parent"]
        country = ctx.resolve_country(arg.get("country"))
        parents = ctx.select_parents(selector)
        if not parents:
            return EvalResult.fail(f"no parent with role '{selector}' given in input")

        def reg_ok(p: dict):
            for nat in p.get("nationalities", []):
                if nat.get("country") == country:
                    return nat.get("registered_by_deadline")
            return None

        results = [reg_ok(p) for p in parents]
        if any(r is True for r in results):
            return EvalResult.ok()
        if any(r is None for r in results):
            return EvalResult.review(f"whether the relevant parent registered with {country} by any applicable deadline is unknown")
        return EvalResult.fail(f"relevant parent did not register with {country} by the applicable deadline")

    if op == "unknown_fact":
        return EvalResult.review(arg["message"])

    raise ValueError(f"unknown condition operator: {op}")
