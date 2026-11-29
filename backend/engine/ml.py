"""Baseline machine learning: leak-free preparation, cross-validated model comparison,
feature importance and a reproducible training script.

Key design choices
  * All preprocessing (impute / scale / one-hot) lives inside an sklearn Pipeline, so each
    cross-validation fold learns it from its own training rows only.
  * Identical rows are kept in the same fold (grouped CV). Otherwise duplicated records
    sit in both train and test and the model is graded on rows it has memorised.
  * The model-building code below (ML_CORE) is executed here AND pasted verbatim into the
    generated script, so the exported code reproduces the engine's scores exactly.
"""

from __future__ import annotations

import time
import warnings
from typing import Callable

import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import cross_val_predict, cross_validate

from .eda import prepare

MAX_ML_ROWS = 20_000
MAX_FOLDS = 5
LEAKAGE_THRESHOLD = 0.95

# --------------------------------------------------------------------------- #
# Shared code: executed by the engine and copied into the exported script.
# --------------------------------------------------------------------------- #
ML_CORE = '''
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import (HistGradientBoostingClassifier, HistGradientBoostingRegressor,
                              RandomForestClassifier, RandomForestRegressor)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.model_selection import GroupKFold, StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


def to_model_frame(df, numeric, categorical):
    """Numbers as float; categories as plain text labels (missing stays NaN)."""
    X = pd.DataFrame(index=df.index)
    for c in numeric:
        X[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
    for c in categorical:
        s = df[c].astype("string")
        X[c] = s.astype(object).where(s.notna(), np.nan)
    return X


def make_preprocessor(numeric, categorical):
    """Fitted inside each CV fold, so test rows never influence imputation or scaling."""
    return ColumnTransformer([
        ("num", Pipeline([("impute", SimpleImputer(strategy="median")),
                          ("scale", StandardScaler())]), numeric),
        # missing categories become their own label: fast, and missingness itself can carry signal
        ("cat", Pipeline([("impute", SimpleImputer(strategy="constant", fill_value="(missing)")),
                          ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]), categorical),
    ])


def duplicate_groups(X, y):
    """Identical rows share a group id, so grouped CV keeps them in the same fold."""
    return pd.factorize(pd.util.hash_pandas_object(pd.concat([X, y], axis=1), index=False))[0]


CLASSIFIERS = {
    "baseline": lambda: DummyClassifier(strategy="most_frequent"),
    # class_weight="balanced": mistakes on a rare class cost as much as on a common one, so imbalanced
    # targets (e.g. 22% loan defaults) aren't "solved" by always predicting the majority.
    "logistic": lambda: LogisticRegression(max_iter=2000, class_weight="balanced"),
    # "balanced_subsample": same idea, per bootstrap sample (scikit-learn 1.9 rejects "balanced" with text labels)
    "random_forest": lambda: RandomForestClassifier(n_estimators=100, min_samples_leaf=2,
                                                    class_weight="balanced_subsample", random_state=0),
    "gradient_boosting": lambda: HistGradientBoostingClassifier(class_weight="balanced", random_state=0),
}
REGRESSORS = {
    "baseline": lambda: DummyRegressor(strategy="mean"),
    "ridge": lambda: Ridge(alpha=1.0),
    "random_forest": lambda: RandomForestRegressor(n_estimators=100, min_samples_leaf=2, random_state=0),
    "gradient_boosting": lambda: HistGradientBoostingRegressor(random_state=0),
}


def make_cv(problem, n_splits):
    if problem == "classification":
        return StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=0)
    return GroupKFold(n_splits=n_splits, shuffle=True, random_state=0)


def make_pipeline(model_key, problem, numeric, categorical):
    models = CLASSIFIERS if problem == "classification" else REGRESSORS
    return Pipeline([("prep", make_preprocessor(numeric, categorical)), ("model", models[model_key]())])
'''.strip("\n")

_core: dict = {}
exec(compile(ML_CORE, "<ml_core>", "exec"), _core)  # noqa: S102 - our own constant code
to_model_frame = _core["to_model_frame"]
duplicate_groups = _core["duplicate_groups"]
make_cv = _core["make_cv"]
make_pipeline = _core["make_pipeline"]
CLASSIFIERS = _core["CLASSIFIERS"]
REGRESSORS = _core["REGRESSORS"]

MODEL_INFO = {
    "baseline": {
        "label": "Baseline (always guess)",
        "description": "Always predicts the most common class (or the average). Any real model must beat this.",
    },
    "logistic": {
        "label": "Logistic regression",
        "description": "A simple linear model: each input pushes the odds of each class up or down.",
    },
    "ridge": {
        "label": "Ridge regression",
        "description": "A straight-line model with a small penalty that keeps it from over-reacting.",
    },
    "random_forest": {
        "label": "Random forest",
        "description": "Hundreds of decision trees vote; captures non-linear patterns and interactions.",
    },
    "gradient_boosting": {
        "label": "Gradient boosting",
        "description": "Trees built one after another, each fixing the previous ones' mistakes.",
    },
}

METRICS = {
    "classification": [
        {"key": "balanced_accuracy", "label": "Balanced accuracy", "higher_is_better": True, "primary": True},
        {"key": "accuracy", "label": "Accuracy", "higher_is_better": True},
        {"key": "f1_macro", "label": "Macro F1", "higher_is_better": True},
    ],
    "regression": [
        {"key": "r2", "label": "R²", "higher_is_better": True, "primary": True},
        {"key": "neg_mean_absolute_error", "label": "MAE", "higher_is_better": False},
        {"key": "neg_root_mean_squared_error", "label": "RMSE", "higher_is_better": False},
    ],
}

ProgressFn = Callable[[str, float], None]


class MLError(ValueError):
    """User-facing reason why models can't be trained."""


def _f(x) -> float | None:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(x) or np.isinf(x) else round(x, 6)


# --------------------------------------------------------------------------- #
# Data preparation
# --------------------------------------------------------------------------- #
def select_features(clean: pd.DataFrame, profile: dict, eda: dict) -> dict:
    target_info = eda["target"]["analysis"]
    if not target_info:
        raise MLError("Choose a target column first — that's what the models will learn to predict.")
    target = target_info["column"]
    problem = target_info["problem_type"]
    prep = prepare(clean, profile)

    excluded = [{"column": c, "reason": r} for c, r in prep.skipped.items()]
    leaks = {d["column"]: d["value"] for d in target_info["drivers"] if (d["value"] or 0) >= LEAKAGE_THRESHOLD}
    numeric, categorical = [], []
    for col, kind in prep.kinds.items():
        if col == target:
            continue
        if col in leaks:
            excluded.append({
                "column": col,
                "reason": f"almost identical to the target (strength {leaks[col]:.2f}) — likely leakage",
            })
            continue
        (numeric if kind == "numeric" else categorical).append(col)
    if not numeric and not categorical:
        raise MLError("No usable input columns are left after removing IDs, constants and the target.")
    return {"target": target, "problem": problem, "numeric": numeric, "categorical": categorical, "excluded": excluded}


def build_xy(clean: pd.DataFrame, spec: dict):
    df = clean[clean[spec["target"]].notna()]
    sampled = len(df) > MAX_ML_ROWS
    if sampled:
        df = df.sample(MAX_ML_ROWS, random_state=0)
    X = to_model_frame(df, spec["numeric"], spec["categorical"])
    if spec["problem"] == "classification":
        s = df[spec["target"]].astype("string")
        y = s.astype(object).rename(spec["target"])
    else:
        y = pd.to_numeric(df[spec["target"]], errors="coerce").astype("float64").rename(spec["target"])
    return X, y, sampled


def _n_splits(y: pd.Series, groups: np.ndarray, problem: str) -> int:
    n_groups = len(np.unique(groups))
    n = min(MAX_FOLDS, n_groups)
    if problem == "classification":
        # every class needs at least n_splits distinct rows
        per_class = pd.Series(groups).groupby(y.to_numpy()).nunique()
        n = min(n, int(per_class.min()))
    return n


# --------------------------------------------------------------------------- #
# Training
# --------------------------------------------------------------------------- #
def train_models(clean: pd.DataFrame, profile: dict, eda: dict, on_progress: ProgressFn | None = None) -> dict:
    report = on_progress or (lambda msg, frac: None)
    spec = select_features(clean, profile, eda)
    problem, target = spec["problem"], spec["target"]
    X, y, sampled = build_xy(clean, spec)
    groups = duplicate_groups(X, y)

    notes: list[str] = []
    if problem == "classification":
        counts = y.value_counts()
        rare = counts[counts < 2].index.tolist()
        if rare:
            keep = ~y.isin(rare)
            X, y, groups = X[keep], y[keep], groups[keep.to_numpy()]
            notes.append(f"Dropped {len(rare)} class(es) with a single row ({', '.join(map(str, rare))}).")
        if y.nunique() < 2:
            raise MLError(f"'{target}' has only one class left, so there is nothing to predict.")

    n_splits = _n_splits(y, groups, problem)
    if n_splits < 2:
        raise MLError("Not enough distinct rows to cross-validate (need at least 2 per class).")

    cv = make_cv(problem, n_splits)
    metrics = METRICS[problem]
    scoring = [m["key"] for m in metrics]
    primary = metrics[0]["key"]

    # Leakage screen: a column that predicts the target almost perfectly *on its own* is
    # usually recorded after the outcome (e.g. a refund amount for "returned"). Exclude it.
    report("Checking inputs for leakage", 0.02)
    leaks = _single_feature_leaks(spec, X, y, groups, cv, problem, primary)
    if leaks:
        for col, score in leaks.items():
            spec["numeric"] = [c for c in spec["numeric"] if c != col]
            spec["categorical"] = [c for c in spec["categorical"] if c != col]
            spec["excluded"].append({
                "column": col,
                "reason": f"predicts the target almost perfectly on its own ({score:.0%}) — likely leakage "
                          "(information only known after the outcome)",
            })
        if not spec["numeric"] and not spec["categorical"]:
            raise MLError("Every input column looks like leakage, so there is nothing fair to train on.")
        X = X[spec["numeric"] + spec["categorical"]]
        groups = duplicate_groups(X, y)
        n_splits = _n_splits(y, groups, problem)
        if n_splits < 2:
            raise MLError("Not enough distinct rows to cross-validate (need at least 2 per class).")
        cv = make_cv(problem, n_splits)
    # Grouped splitting loops over every group in Python (seconds on 20k rows), so compute the folds ONCE
    # and reuse them everywhere. Same folds as make_cv() would produce, so the exported script still matches.
    splits = list(cv.split(X, y, groups))
    keys = list(CLASSIFIERS if problem == "classification" else REGRESSORS)

    leaderboard = []
    for i, key in enumerate(keys):
        report(f"Training {MODEL_INFO[key]['label']}", 0.05 + 0.6 * i / len(keys))
        pipe = make_pipeline(key, problem, spec["numeric"], spec["categorical"])
        start = time.perf_counter()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = cross_validate(pipe, X, y, cv=splits, scoring=scoring, error_score=np.nan)
        scores = {}
        for m in metrics:
            vals = res[f"test_{m['key']}"]
            sign = -1 if m["key"].startswith("neg_") else 1
            scores[m["key"]] = {"mean": _f(np.nanmean(vals) * sign), "std": _f(np.nanstd(vals)),
                                "folds": [_f(v * sign) for v in vals]}
        leaderboard.append({
            "model": key, **MODEL_INFO[key], "is_baseline": key == "baseline", "scores": scores,
            "seconds": round(time.perf_counter() - start, 2),
        })

    real = [m for m in leaderboard if not m["is_baseline"]]
    best = max(real, key=lambda m: m["scores"][primary]["mean"] or -np.inf)
    for m in leaderboard:
        m["is_best"] = m is best
    baseline = next(m for m in leaderboard if m["is_baseline"])

    n_unique = int(len(np.unique(groups)))
    dup_rows = int(len(y) - n_unique)

    report("Checking how optimistic a naive split would be", 0.7)
    leaky = _leaky_score(best["model"], spec, X, y, problem, primary, n_splits) if dup_rows else None

    report("Measuring which inputs matter", 0.78)
    importance = _importance(best["model"], spec, X, y, splits, primary, problem)

    report("Building the error breakdown", 0.92)
    details = _best_details(best["model"], spec, X, y, splits, problem)

    result = {
        "target": target,
        "problem_type": problem,
        "n_rows": int(len(y)),
        "sampled": sampled,
        "features": [{"column": c, "kind": "numeric"} for c in spec["numeric"]]
        + [{"column": c, "kind": "categorical"} for c in spec["categorical"]],
        "excluded": spec["excluded"],
        "evaluation": {"method": "grouped_cv", "folds": n_splits, "unique_rows": n_unique, "duplicate_rows": dup_rows},
        "metrics": metrics,
        "primary_metric": primary,
        "leaderboard": leaderboard,
        "best": {"model": best["model"], "label": best["label"], "leaky_score": leaky, "importance": importance, **details},
        "notes": notes,
    }
    result["summary"] = _summary(result, best, baseline)
    report("Done", 1.0)
    return result


LEAK_SINGLE_FEATURE = 0.98
LEAK_SAMPLE = 5000
IMPORTANCE_FOLDS = 3
IMPORTANCE_ROWS = 2000


def _single_feature_leaks(spec, X, y, groups, cv, problem, primary) -> dict[str, float]:
    """Columns whose shallow one-column tree scores ≥ LEAK_SINGLE_FEATURE (CV, primary metric)."""
    from sklearn.pipeline import Pipeline
    from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

    make_preprocessor = _core["make_preprocessor"]
    tree = DecisionTreeClassifier if problem == "classification" else DecisionTreeRegressor
    # A leak is obvious even on a sample: screen on <= LEAK_SAMPLE rows with 3 folds (fast on big files).
    if len(X) > LEAK_SAMPLE:
        pick = np.random.default_rng(0).choice(len(X), LEAK_SAMPLE, replace=False)
        Xs, ys, gs = X.iloc[pick], y.iloc[pick], groups[pick]
    else:
        Xs, ys, gs = X, y, groups
    screen_splits = list(make_cv(problem, min(3, _n_splits(ys, gs, problem))).split(Xs, ys, gs))
    out = {}
    for col in list(X.columns):
        num = [col] if col in spec["numeric"] else []
        cat = [col] if col in spec["categorical"] else []
        pipe = Pipeline([("prep", make_preprocessor(num, cat)), ("model", tree(max_depth=3, random_state=0))])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = cross_validate(pipe, Xs[[col]], ys, cv=screen_splits, scoring=primary, error_score=np.nan)
        score = float(np.nanmean(res["test_score"]))
        if score >= LEAK_SINGLE_FEATURE:
            out[col] = score
    return out


def _leaky_score(key, spec, X, y, problem, primary, n_splits) -> float | None:
    """Same model scored with an ordinary (non-grouped) split — what you'd get if you ignored duplicates."""
    from sklearn.model_selection import KFold, StratifiedKFold

    cv = (StratifiedKFold if problem == "classification" else KFold)(n_splits=n_splits, shuffle=True, random_state=0)
    pipe = make_pipeline(key, problem, spec["numeric"], spec["categorical"])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = cross_validate(pipe, X, y, cv=cv, scoring=primary, error_score=np.nan)
    return _f(np.nanmean(res["test_score"]))


def _importance(key, spec, X, y, splits, primary, problem) -> list[dict]:
    """Permutation importance on each held-out fold, averaged: how much the score drops when a column is shuffled."""
    totals: dict[str, list[float]] = {c: [] for c in X.columns}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for fold, (train_idx, test_idx) in enumerate(splits):
            if fold == IMPORTANCE_FOLDS:
                break  # a few held-out folds give a stable ranking; all of them just cost time
            if len(test_idx) > IMPORTANCE_ROWS:
                test_idx = np.random.default_rng(fold).choice(test_idx, IMPORTANCE_ROWS, replace=False)
            pipe = make_pipeline(key, problem, spec["numeric"], spec["categorical"])
            pipe.fit(X.iloc[train_idx], y.iloc[train_idx])
            r = permutation_importance(pipe, X.iloc[test_idx], y.iloc[test_idx], scoring=primary,
                                       n_repeats=3, random_state=0)
            for col, v in zip(X.columns, r.importances_mean):
                totals[col].append(float(v))
    out = [{"column": c, "mean": _f(np.mean(v)), "std": _f(np.std(v))} for c, v in totals.items()]
    out.sort(key=lambda d: -(d["mean"] or 0))
    return out


def _best_details(key, spec, X, y, splits, problem) -> dict:
    pipe = make_pipeline(key, problem, spec["numeric"], spec["categorical"])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        pred = cross_val_predict(pipe, X, y, cv=splits)
    if problem == "classification":
        labels = y.value_counts().index.tolist()
        cm = confusion_matrix(y, pred, labels=labels)
        per_class = []
        for i, lab in enumerate(labels):
            support = int(cm[i].sum())
            predicted = int(cm[:, i].sum())
            per_class.append({
                "label": str(lab), "support": support,
                "recall": _f(cm[i, i] / support) if support else None,
                "precision": _f(cm[i, i] / predicted) if predicted else None,
            })
        return {"confusion": {"labels": [str(l) for l in labels], "matrix": cm.tolist()}, "per_class": per_class}

    pred = pd.Series(pred, index=y.index)
    resid = (pred - y).abs()
    bins = pd.qcut(y, q=min(10, y.nunique()), duplicates="drop")
    points = [
        {"actual": _f(y[g.index].mean()), "predicted": _f(g.mean()), "n": int(len(g))}
        for _, g in pred.groupby(bins, observed=True)
    ]
    return {"regression": {"points": points, "mae": _f(resid.mean()), "median_abs_error": _f(resid.median())}}


# --------------------------------------------------------------------------- #
# Explanations
# --------------------------------------------------------------------------- #
def _summary(r: dict, best: dict, baseline: dict) -> dict:
    target, primary = r["target"], r["primary_metric"]
    b = best["scores"]
    base = baseline["scores"]
    folds = r["evaluation"]["folds"]
    top = [i["column"] for i in r["best"]["importance"][:3] if (i["mean"] or 0) > 0]
    top_txt = ", ".join(top[:-1]) + (f" and {top[-1]}" if len(top) > 1 else (top[0] if top else ""))
    leaky = r["best"]["leaky_score"]
    honest = b[primary]["mean"] or 0
    gap = (leaky - honest) if leaky is not None else 0

    if r["problem_type"] == "classification":
        acc, bal = b["accuracy"]["mean"] or 0, b["balanced_accuracy"]["mean"] or 0
        base_acc = base["accuracy"]["mean"] or 0
        business = (
            f"The best model ({best['label'].lower()}) predicts the right {target} for about {acc:.0%} of records, "
            f"versus {base_acc:.0%} by always guessing the most common answer."
        )
        analyst = (
            f"{best['label']}: balanced accuracy {bal:.3f} ± {b['balanced_accuracy']['std']:.3f}, accuracy {acc:.3f}, "
            f"macro-F1 {b['f1_macro']['mean']:.3f} ({folds}-fold grouped CV). Baseline balanced accuracy "
            f"{base['balanced_accuracy']['mean']:.3f}."
        )
        learn = (
            f"We split the rows into {folds} parts, trained each model on {folds - 1} of them and tested it on the part "
            f"it hadn't seen — {folds} times. {best['label']} did best with a balanced accuracy of {bal:.0%}: the average "
            f"hit rate across the {target} classes, so a rare class counts as much as a common one. Guessing the most "
            f"common class would score {base['balanced_accuracy']['mean']:.0%}."
        )
    else:
        r2 = b["r2"]["mean"] or 0
        mae = b["neg_mean_absolute_error"]["mean"] or 0
        business = (
            f"The best model ({best['label'].lower()}) explains about {max(r2, 0):.0%} of the differences in {target}; "
            f"its predictions are typically off by about {mae:.3g}."
        )
        analyst = (
            f"{best['label']}: R² {r2:.3f} ± {b['r2']['std']:.3f}, MAE {mae:.4g}, RMSE "
            f"{b['neg_root_mean_squared_error']['mean']:.4g} ({folds}-fold grouped CV). Baseline R² {base['r2']['mean']:.3f}."
        )
        learn = (
            f"We trained each model on {folds - 1} of {folds} parts of the data and tested it on the remaining part, "
            f"{folds} times. {best['label']} did best: R² = {r2:.2f} means it explains {max(r2, 0):.0%} of the variation in "
            f"{target} (0% = no better than predicting the average, 100% = perfect). On average it is off by {mae:.3g}."
        )

    # Be explicit when the model barely beats (or doesn't beat) guessing.
    if r["problem_type"] == "classification":
        majority = str(r["best"]["confusion"]["labels"][0]) if r["best"].get("confusion") else "the most common class"
        if acc <= base_acc + 0.005:
            note = (
                f" Note: always guessing '{majority}' is already right {base_acc:.0%} of the time, and the model doesn't "
                "beat that on plain accuracy — its value is in catching the rarer outcome more often."
            )
            business += note
            learn += note + " That is why we rank models by balanced accuracy instead."
            analyst += f" Accuracy does not beat the majority baseline ({base_acc:.3f})."
        gain = (b["balanced_accuracy"]["mean"] or 0) - (base["balanced_accuracy"]["mean"] or 0)
    else:
        gain = (b["r2"]["mean"] or 0) - (base["r2"]["mean"] or 0)
    if gain < 0.1:
        weak = f" Overall the signal is weak: these columns only modestly predict {target}."
        business += weak
        learn += weak
        analyst += f" Weak signal (+{gain:.3f} over baseline)."
    elif gain < 0.25:
        moderate = (f" The signal is moderate: clearly better than guessing, but with enough mistakes that it suits "
                    f"prioritising which cases to check, not deciding {target} automatically.")
        business += moderate
        learn += moderate
        analyst += f" Moderate signal (+{gain:.3f} over baseline)."

    if top_txt:
        business += f" The most useful inputs are {top_txt}."
        learn += (
            f" To see which inputs matter, we shuffled one column at a time and measured how much the score dropped: "
            f"{top_txt} matter most."
        )
        analyst += f" Top permutation importance: {top_txt}."

    dups = r["evaluation"]["duplicate_rows"]
    if dups:
        learn += (
            f" Important: {dups} rows are exact copies of others, so we kept copies together in the same part. "
            "Otherwise the model would be tested on rows it had already memorised."
        )
        if gap > 0.005:
            pts = round(gap * 100)
            learn += (
                f" Ignoring that would have inflated the score to {leaky:.0%} — "
                f"{pts} percentage point{'s' if pts != 1 else ''} too optimistic."
            )
            analyst += f" Naive (ungrouped) CV would report {leaky:.3f} (+{gap:.3f}, leakage from {dups} duplicate rows)."
            business += " We tested it honestly: duplicate records were never used to check themselves."
    return {"business": business, "analyst": analyst, "learn": learn}


# --------------------------------------------------------------------------- #
# Reproducible script
# --------------------------------------------------------------------------- #
def training_parts(result: dict) -> dict[str, str]:
    """The training code in logical chunks (used for the script and for notebook cells)."""
    numeric = [f["column"] for f in result["features"] if f["kind"] == "numeric"]
    categorical = [f["column"] for f in result["features"] if f["kind"] == "categorical"]
    problem = result["problem_type"]
    scoring = [m["key"] for m in result["metrics"]]
    keys = list(CLASSIFIERS if problem == "classification" else REGRESSORS)
    rare_drop = ""
    if problem == "classification":
        rare_drop = (
            "counts = y.value_counts()\n"
            "keep = ~y.isin(counts[counts < 2].index)\n"
            "X, y = X[keep], y[keep]\n"
        )
    target_conv = (
        "y = df[TARGET].astype('string').astype(object).rename(TARGET)"
        if problem == "classification"
        else "y = pd.to_numeric(df[TARGET], errors='coerce').astype('float64').rename(TARGET)"
    )
    sample = f"model_df = model_df.sample({MAX_ML_ROWS}, random_state=0)\n" if result["sampled"] else ""
    setup = f"""TARGET = {result['target']!r}
NUMERIC = {numeric!r}
CATEGORICAL = {categorical!r}
PROBLEM = {problem!r}
N_SPLITS = {result['evaluation']['folds']}

model_df = df[df[TARGET].notna()]
{sample}X = to_model_frame(model_df, NUMERIC, CATEGORICAL)
{target_conv.replace("df[TARGET]", "model_df[TARGET]")}
{rare_drop}groups = duplicate_groups(X, y)  # identical rows stay in the same fold
cv = make_cv(PROBLEM, N_SPLITS)
"""
    evaluate = f"""from sklearn.model_selection import cross_validate

results = {{}}
for key in {keys!r}:
    pipe = make_pipeline(key, PROBLEM, NUMERIC, CATEGORICAL)
    scores = cross_validate(pipe, X, y, groups=groups, cv=cv, scoring={scoring!r}, error_score=np.nan)
    results[key] = {{m: abs(np.nanmean(scores['test_' + m])) for m in {scoring!r}}}

leaderboard = pd.DataFrame(results).T.sort_values({scoring[0]!r}, ascending=False)
print(leaderboard.round(4))
"""
    final = f"""# Fit the best model on all rows, ready to use: final_model.predict(new_rows)
final_model = make_pipeline({result['best']['model']!r}, PROBLEM, NUMERIC, CATEGORICAL).fit(X, y)
"""
    return {"core": ML_CORE, "setup": setup, "evaluate": evaluate, "final": final}


def training_script(cleaning_code: str, result: dict) -> str:
    """Cleaning code + the exact ML_CORE + the evaluation the engine ran."""
    parts = training_parts(result)
    bar = "# " + "=" * 74
    sections = "\n\n".join(parts[k].rstrip() for k in ("core", "setup", "evaluate", "final"))
    return f"{cleaning_code.rstrip()}\n\n{bar}\n# Machine learning (generated)\n{bar}\n{sections}\n"
