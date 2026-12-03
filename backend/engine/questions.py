"""Questions a user can ask about *this* dataset — generated, then verified.

How it works for any new file (nothing is hard-coded per dataset):
  1. Candidate questions are built from templates filled with the dataset's own vocabulary:
     its target and classes, its numeric and category columns, its strongest relationships,
     its most specific finding (e.g. "91% of Salespersons have Insomnia"), and its data issues.
  2. Every candidate is run through the same rule-based Ask engine the user talks to, and is kept
     only if Ask answers it the way the template intends (a count question must give a count…).
  3. Near-duplicates are dropped, so the list is varied — and every question shown works in Ask.
"""

from __future__ import annotations

from .insights import best_lift

MAX_QUESTIONS = 15
REDUNDANT = 0.9  # numbers this strongly linked to an already-chosen one add little (Systolic vs Diastolic BP)


def _cats(eng, exclude=(), max_levels=25) -> list[str]:
    out = []
    for c, k in eng.vocab.kinds.items():
        if k == "categorical" and c not in exclude and 2 <= eng.df[c].nunique() <= max_levels:
            out.append(c)
    return out


def _nums(eng, exclude=()) -> list[str]:
    return [c for c, k in eng.vocab.kinds.items() if k == "numeric" and c not in exclude]


def _strength(eng, a: str, b: str) -> float:
    pairs = getattr(eng, "_pair_strength", None)
    if pairs is None:  # index the pairs once: wide files have hundreds of them
        pairs = {frozenset((p["a"], p["b"])): p["value"] or 0 for p in (eng.eda.get("associations") or {}).get("pairs", [])}
        eng._pair_strength = pairs
    return pairs.get(frozenset((a, b)), 0.0)


def _diverse(eng, cols: list[str]) -> list[str]:
    """Keep the order, but skip a column nearly identical to one already kept."""
    kept: list[str] = []
    for c in cols:
        if all(_strength(eng, c, k) < REDUNDANT for k in kept):
            kept.append(c)
    return kept


def candidate_questions(eng) -> list[tuple[str, str, set[str]]]:
    """(question, category, intents that count as a correct answer), most useful first."""
    eda, profile = eng.eda, eng.profile
    t = eda["target"]["analysis"]
    target = t["column"] if t else None
    drivers = [d["column"] for d in (t or {}).get("drivers", [])]

    def rank(c):
        return drivers.index(c) if c in drivers else len(drivers)

    nums = _diverse(eng, sorted(_nums(eng, exclude={target}), key=rank))
    # richer categories (3+ labels) read better than yes/no flags, then by link to the target
    cats = sorted(_cats(eng, exclude={target}), key=lambda c: (eng.df[c].nunique() == 2, rank(c)))
    qs: list[tuple[str, str, set[str]]] = []

    # --- about the outcome -------------------------------------------------------
    if target:
        qs.append((f"What affects {target}?", "outcome", {"drivers"}))
        if t["problem_type"] == "classification":
            rare = t["classes"][-1]["value"]
            qs.append((f"How many records have {target} {rare}?", "outcome", {"count"}))
            for ins in eda.get("insights") or []:
                ch = ins.get("chart") or {}
                if ins["kind"] == "target_driver" and ch.get("type") == "stacked_share":
                    lift = best_lift(ch, profile["n_rows"])
                    if lift:
                        qs.append((f"What percentage of {lift['row']} records have {ch['series_column']} {lift['cls']}?",
                                   "outcome", {"count"}))
                        break
            if cats:
                qs.append((f"What percentage of each {cats[0]} have {target} {rare}?", "outcome", {"rate_by"}))
            for num in nums[:2]:
                qs.append((f"Average {num} by {target}", "outcome", {"group_aggregate"}))
            qs.append((f"How many records per {target}?", "outcome", {"count_by"}))
        else:
            for cat in cats[:2]:
                qs.append((f"Average {target} by {cat}", "outcome", {"group_aggregate"}))
            if cats:
                qs.append((f"Which {cats[0]} has the highest average {target}?", "outcome", {"group_aggregate"}))
            qs.append((f"Distribution of {target}", "outcome", {"describe"}))

    # --- comparisons between groups (mixed pairs, not every combination) --------
    combos = [(0, 0), (1, 1), (2, 0)]
    for ci, ni in combos:
        if ci < len(cats) and ni < len(nums):
            qs.append((f"Which {cats[ci]} has the highest average {nums[ni]}?", "compare", {"group_aggregate"}))

    # --- relationships -------------------------------------------------------------
    pairs = [pp for pp in (eda.get("associations") or {}).get("pairs", []) if target not in (pp["a"], pp["b"])]
    used_pairs = 0
    for pp in pairs:
        if used_pairs == 2:
            break
        if (pp["value"] or 0) >= 0.98:  # near-identical columns (sanctioned vs disbursed) are not interesting
            continue
        qs.append((f"Relationship between {pp['a']} and {pp['b']}", "relationship", {"relationship"}))
        used_pairs += 1

    # --- shape of the data -------------------------------------------------------
    for num in nums[:2]:
        qs.append((f"Distribution of {num}", "explore", {"describe"}))
    for cat in cats[:2]:
        qs.append((f"Most common {cat}", "explore", {"top_values", "count_by"}))
    outlier_col = next((n for n in nums if any(w["code"] == "outliers" for w in profile["columns"][n]["warnings"])), None)
    if outlier_col:
        qs.append((f"Outliers in {outlier_col}", "quality", {"outliers"}))

    # --- data quality ---------------------------------------------------------------
    if profile["missing_cells"]:
        qs.append(("Which columns have missing values?", "quality", {"missing"}))
    if profile["duplicate_rows_ignoring_ids"]:
        qs.append(("Are there duplicate rows?", "quality", {"duplicates"}))
    qs.append(("Give me a summary of the data", "explore", {"overview"}))
    return qs


def suggest_questions(eng, limit: int = MAX_QUESTIONS) -> list[dict]:
    """Verified questions: each was answered by the Ask engine, in the intended way."""
    out: list[dict] = []
    seen_answers: set[tuple[str, str]] = set()
    seen_q: set[str] = set()
    for question, category, intents in candidate_questions(eng):
        key = question.lower()
        if key in seen_q:
            continue
        seen_q.add(key)
        try:
            a = eng.ask(question)
        except Exception:  # pragma: no cover - a template that trips the engine is simply skipped
            continue
        if not a["ok"] or a["intent"] not in intents:
            continue
        sig = (a["intent"], a["understood"])
        if sig in seen_answers:  # two phrasings that compute the same thing
            continue
        seen_answers.add(sig)
        out.append({"question": question, "category": category, "intent": a["intent"]})
        if len(out) == limit:
            break
    return out
