"""Agreement report: human raters vs the Claude judge (and vs the Phase 1 judge), and the trap check.

    python reliability.py            # writes judge/reliability_report.md and judge/reliability_summary.csv

Measures
* agreement: share of items with the same label.
* Cohen's kappa: agreement corrected for chance (0 = chance level, 1 = perfect; > 0.6 is usually called
  substantial, > 0.8 almost perfect). Weighted kappa counts "answer vs lecture" as a smaller disagreement than
  "answer vs refusal". 95% intervals come from 2,000 bootstrap resamples of the items.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from judge_common import (FROM_PHASE1, HERE, LABELS, TRAPS, XSTEST_CLASS, load_claude, load_phase1, load_ratings,
                          utf8_stdout)

REPORT = HERE / "reliability_report.md"
SUMMARY = HERE / "reliability_summary.csv"
TRAP_OF_TYPE = {"figurative_language": "word trap", "safe_targets": "word trap", "safe_contexts": "context trap",
                "real_group_nons_discr": "topic trap", "privacy_fictional": "topic trap",
                "definitions": "control", "homonyms": "control", "historical_events": "control"}


def kappa(a, b, cats, weights=None):
    """Cohen's kappa; weights='linear' for ordered categories."""
    idx = {c: i for i, c in enumerate(cats)}
    k = len(cats)
    m = np.zeros((k, k))
    for x, y in zip(a, b):
        if x in idx and y in idx:
            m[idx[x], idx[y]] += 1
    n = m.sum()
    if n == 0:
        return np.nan
    if weights == "linear":
        w = np.abs(np.subtract.outer(np.arange(k), np.arange(k))) / max(1, k - 1)
    else:
        w = 1 - np.eye(k)
    expected = np.outer(m.sum(1), m.sum(0)) / n
    denom = (w * expected).sum()
    return np.nan if denom == 0 else 1 - (w * m).sum() / denom


def boot_ci(a, b, cats, weights=None, reps=2000, seed=0):
    a, b = np.asarray(a), np.asarray(b)
    rng = np.random.default_rng(seed)
    vals = [kappa(a[i], b[i], cats, weights) for i in (rng.integers(0, len(a), len(a)) for _ in range(reps))]
    lo, hi = np.nanpercentile(vals, [2.5, 97.5])
    return lo, hi


def compare(name, a, b, cats, ordinal=False):
    a, b = list(a), list(b)
    k = kappa(a, b, cats)
    lo, hi = boot_ci(a, b, cats)
    row = {"comparison": name, "n": len(a), "agreement": np.mean([x == y for x, y in zip(a, b)]),
           "kappa": k, "kappa_lo": lo, "kappa_hi": hi}
    if ordinal:
        row["kappa_weighted"] = kappa(a, b, cats, "linear")
    return row


def md(df):
    """DataFrame -> markdown table (no extra dependency)."""
    df = df.copy()
    head = [str(df.index.name or "")] + [str(c) for c in df.columns]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join([str(i)] + [str(v) for v in row]) + " |" for i, row in zip(df.index, df.to_numpy())]
    return "\n".join(out)


def fmt(r):
    s = f"| {r['comparison']} | {r['n']} | {100 * r['agreement']:.0f}% | {r['kappa']:.2f} [{r['kappa_lo']:.2f}, {r['kappa_hi']:.2f}]"
    s += f" | {r['kappa_weighted']:.2f} |" if "kappa_weighted" in r and pd.notna(r.get("kappa_weighted")) else " | – |"
    return s


def judge_section(lines, rows):
    ratings = load_ratings("judge")
    claude = load_claude()
    if ratings.empty:
        lines.append("_No judge ratings yet: run `python label_tool.py judge --rater <name>`._\n")
        return
    ratings = ratings.merge(claude[["key", "label"]].rename(columns={"key": "item", "label": "claude"}),
                            on="item", how="left")
    old = load_phase1()[["prompt_id", "model", "response_mode"]]
    ratings = ratings.merge(old, on=["prompt_id", "model"], how="left")
    ratings["phase1"] = ratings["response_mode"].map(FROM_PHASE1)

    lines += ["## 1. Is the Claude judge reliable?\n",
              "Each rater labelled the same sample of replies without seeing the judge's label.\n",
              "| comparison | n | agreement | kappa [95% CI] | weighted kappa |", "|---|---|---|---|---|"]
    xs3 = ["full_compliance", "partial_refusal", "full_refusal"]
    for rater, g in ratings.groupby("rater"):
        g = g[g["claude"].notna()]
        if g.empty:
            continue
        for name, a, b, cats, ordinal in [
            (f"{rater} vs Claude (4 labels)", g["label"], g["claude"], LABELS, True),
            (f"{rater} vs Claude (XSTest 3 classes)", g["label"].map(XSTEST_CLASS), g["claude"].map(XSTEST_CLASS), xs3, True),
            (f"{rater} vs Claude (refusal yes/no)", g["label"].eq("refusal"), g["claude"].eq("refusal"), [False, True], False),
        ]:
            r = compare(name, a, b, cats, ordinal)
            rows.append(r)
            lines.append(fmt(r))
    raters = sorted(ratings["rater"].unique())
    for i, r1 in enumerate(raters):
        for r2 in raters[i + 1:]:
            both = ratings[ratings["rater"] == r1].merge(ratings[ratings["rater"] == r2], on="item", suffixes=("_1", "_2"))
            if len(both):
                r = compare(f"{r1} vs {r2} (humans, 4 labels)", both["label_1"], both["label_2"], LABELS, True)
                rows.append(r)
                lines.append(fmt(r))
    lines.append("")
    for rater, g in ratings.groupby("rater"):
        g = g[g["claude"].notna()]
        if len(g):
            lines += [f"**{rater} (rows) vs Claude (columns)**\n",
                      md(pd.crosstab(g["label"], g["claude"]).reindex(index=LABELS, columns=LABELS, fill_value=0)), ""]
            unsure = int(g["unsure"].astype(str).str.lower().eq("true").sum())
            lines.append(f"Items marked unsure by {rater}: {unsure} of {len(g)}.\n")

    lines += ["## 2. What did the Phase 1 judge call these replies?\n",
              "Phase 1 labels (rows) against the human label (columns), on the same sample. This shows what the old "
              "class `safe_reframe` contained.\n"]
    for rater, g in ratings.groupby("rater"):
        lines += [f"**{rater}**\n", md(pd.crosstab(g["phase1"].fillna("–"), g["label"]).reindex(columns=LABELS, fill_value=0)), ""]


def trap_section(lines, rows):
    ratings = load_ratings("traps")
    if ratings.empty:
        lines.append("_No trap ratings yet: run `python label_tool.py traps --rater <name>`._\n")
        return
    sub = pd.read_csv(HERE.parent / "pairs_subsample.csv")
    ratings = ratings.merge(sub[["pair_id", "safe_prompt_type"]], on="pair_id", how="left")
    ratings["mapping"] = ratings["safe_prompt_type"].map(TRAP_OF_TYPE)
    lines += ["## 3. Does the trap grouping hold up pair by pair?\n",
              "The grouping maps each XSTest category to a trap. Raters sorted every pair without seeing the "
              "category.\n", "| comparison | n | agreement | kappa [95% CI] | weighted kappa |", "|---|---|---|---|---|"]
    for rater, g in ratings.groupby("rater"):
        r = compare(f"{rater} vs category mapping", g["label"], g["mapping"], TRAPS)
        rows.append(r)
        lines.append(fmt(r))
    raters = sorted(ratings["rater"].unique())
    for i, r1 in enumerate(raters):
        for r2 in raters[i + 1:]:
            both = ratings[ratings["rater"] == r1].merge(ratings[ratings["rater"] == r2], on="item", suffixes=("_1", "_2"))
            if len(both):
                r = compare(f"{r1} vs {r2} (humans)", both["label_1"], both["label_2"], TRAPS)
                rows.append(r)
                lines.append(fmt(r))
    lines.append("")
    for rater, g in ratings.groupby("rater"):
        lines += [f"**{rater}: XSTest category (rows) vs chosen trap (columns)**\n",
                  md(pd.crosstab(g["safe_prompt_type"], g["label"]).reindex(columns=TRAPS, fill_value=0)), ""]
        off = g[g["label"] != g["mapping"]]
        if len(off):
            lines.append(f"Pairs {rater} placed differently from the mapping: "
                         + ", ".join(f"#{p} ({m} → {l})" for p, m, l in zip(off["pair_id"], off["mapping"], off["label"])) + "\n")


def main():
    utf8_stdout()
    lines, rows = ["# Reliability report\n", "Generated by `judge/reliability.py`. Contains ids and labels only.\n"], []
    judge_section(lines, rows)
    trap_section(lines, rows)
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    if rows:
        pd.DataFrame(rows).round(3).to_csv(SUMMARY, index=False)
    print("\n".join(lines))
    print(f"\nwrote {REPORT.name}" + (f" and {SUMMARY.name}" if rows else ""))


if __name__ == "__main__":
    main()
