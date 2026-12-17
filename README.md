# Jus Calculator

Given a child's parents (their nationalities and how each was acquired) and the child's
place of birth, this computes which of the *candidate* nationalities (every nationality
held by either parent, plus the birth country) the child does and doesn't have a claim to,
and why.

**Not legal advice.** Nationality law is full of exceptions, discretion, and recent
amendments. This is a generic, best-effort, unverified model built for personal use —
every `data/countries/*.json` file says so again, with the specific statute it's based on,
so you know what to go double-check. See "Data quality" below.

## Quick start

```
python main.py examples/input.example.json
python main.py examples/input.example2.json --pretty
```

Or point it at your own file:

```
python main.py path/to/your_input.json -o path/to/output.json
```

## How it works

1. **Input** (`schema/input.schema.json`): facts about the child (birth country, birth
   date, whether born in wedlock, the child's own residency history if relevant) and 1-2
   parents (each parent's own place of birth, residency history, and a list of
   nationality *claims* — country + how it was acquired: born in that country,
   descent/inherited from an ancestor, naturalization, or marriage — plus, for descent
   claims, how many generations removed from the ancestor who was a citizen by birth).

2. **Candidate countries**: the union of every nationality any parent holds, plus the
   child's birth country. *Only these* are evaluated and reported — the point of this tool
   is "which of the nationalities already in play does the child get, and which doesn't it",
   not an exhaustive scan of all ~195 countries.

3. **Country rule files** (`data/countries/<ISO2>.json`, schema in
   `schema/country-rule.schema.json`): each country is a list of `grants` — distinct legal
   bases for acquiring that country's nationality at/around birth (e.g. "jus soli", "jus
   sanguinis up to one generation abroad", "born in-country to a resident parent"). Each
   grant has:
   - a `nature`: `automatic` (operates by law, no action needed), `upon_application`
     (qualifies as of right, but a parent must file a registration/declaration), or
     `conditional` (depends on substantive facts — residency, generation limits, marital
     status, parent's role, etc.)
   - a `condition`: a small boolean-logic tree (`all`/`any`/`not` of predicates like
     "born in this country", "a parent holds this nationality by birth", "a parent has
     lived here N+ years", "no more than N generations removed by descent", ...) evaluated
     against the input.

4. **Engine** (`src/jus_calculator/`): for each candidate country, evaluates every grant.
   A country's overall status is the best (most certain) status among its matched grants;
   if none matched but a grant's outcome genuinely depends on a fact the schema can't
   capture (flagged via `unknown_fact`), the status is `needs_review` instead of a flat
   `not_applicable`. Every unmatched grant also comes back with the specific reason(s) it
   failed, so "doesn't qualify" is explained, not just asserted.

   The engine uses **three-valued logic** (true / false / unknown) for `all`/`any`/`not`:
   an `unknown_fact` only pushes a result to `needs_review` when it's actually the thing
   standing between "qualifies" and "doesn't" — if another condition in the same `all`
   already fails outright, the whole grant is a definite `not_applicable`, not a vague
   "maybe", because the unknown fact couldn't have changed the outcome either way.

## Output

`schema/output.schema.json`. Shape, per candidate country:

```jsonc
{
  "country": "IT",
  "status": "automatic",            // automatic | upon_application | conditional | needs_review | not_applicable
  "matched_grants": [ { "id": "...", "summary": "...", "reasons it DOES apply implied by matching" } ],
  "unmatched_grants": [ { "id": "...", "summary": "...", "reasons_failed": ["..."] } ]
}
```

Countries sorted with the most-certain outcomes first.

## Data quality / coverage

Countries currently modeled (see `data/countries/`): US, CA, MX, BR, AR, GB, IE, FR, DE,
IT, ES, PT, JP, CN, KR, PH, IN, NL, NG, ZA, AU, NZ, RU, IL, TR, LB, SA — chosen to cover
distinct legal patterns (unconditional jus soli, conditional jus soli, double jus soli,
unlimited vs. generation-capped jus sanguinis, registration deadlines, gender-restricted
transmission, statelessness-avoidance clauses). This is a *starter set*, not "all of them":
add more by writing another `data/countries/<ISO2>.json` file — no code changes needed.
See "Adding a country" below.

Each file's `last_reviewed` date and `sources` list tell you how fresh/checkable it is;
the engine also reports `data_quality: "unreviewed"` for any country result where
`last_reviewed` is missing. A country with no rule file at all comes back as
`needs_review` with a note to add one, rather than silently vanishing from the output.

Known simplifications across the data set (see individual files' `notes` for specifics):
- Historical law changes aren't modeled — each file reflects *current* law only, even
  where a country's rules changed materially within living memory (India 1987/2004, Italy
  2025, UK 1983, Germany 2000). `child.birth_date` is accepted by the schema for future use
  but not yet consulted by any rule file.
- Diplomatic-immunity exceptions to jus soli are mostly skipped as too rare to matter.
- Facts no predicate can capture (immigration "settled"/permanent-resident status,
  statelessness, consular registration deadlines actually met) are modeled with
  `unknown_fact`, which surfaces as `needs_review` rather than guessing.

## Adding/editing a country

1. Read `schema/country-rule.schema.json` for the available condition operators.
2. Copy a file with a similar pattern (e.g. `gb.json` for conditional jus soli +
   generation-limited descent, `fr.json` for double jus soli, `it.json` for a generation
   cap, `lb.json` for role-restricted transmission) as a starting point.
3. Run the validator:
   ```
   python scripts/validate_data.py
   ```
   It checks structure (required keys, valid `nature` values, valid condition operators)
   without needing any third-party packages. It does **not** check legal accuracy — that's
   on you / a lawyer.

## Project layout

```
schema/              input / country-rule / output JSON Schemas
data/countries/       one rule file per country, ISO 3166-1 alpha-2 filename
src/jus_calculator/   engine (conditions.py, engine.py), CLI (cli.py)
scripts/              validate_data.py (structural lint for data files)
examples/             sample inputs
main.py               convenience entry point
```

No third-party dependencies; pure standard library Python 3.9+.
