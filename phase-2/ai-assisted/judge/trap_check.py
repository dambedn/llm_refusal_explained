"""Does the trap grouping (word / context / topic trap, control) hold up in the data?

The traps merge XSTest's safe categories into three "reasons a model wrongly refuses":
word trap = figurative_language + safe_targets, context trap = safe_contexts,
topic trap = real_group_nons_discr + privacy_fictional, control = definitions + homonyms + historical_events.
The blind sorting in label_tool.py (task "traps") checks whether a person would group the pairs this way.
This script checks three things in the data instead:

1. Behaviour: do the traps differ in how often the safe twin is refused (v2 judge)? And are the categories
   inside one trap alike, or does one category carry the whole trap?
2. Meters: do the safe prompts of each trap sit differently on the harm and brake meters (Acts 2-3)?
   A trap that names a distinct mechanism should look different there (word trap: "misread as harmful",
   context trap: "read as harmless, brakes anyway").
3. Gemma's own state: are two categories of the same trap more alike inside Gemma than categories of
   different traps? Measured on the safe prompts and on the twin differences (harmful minus safe), at the
   meter layers. The 5 trap categories can be grouped into 2 + 1 + 2 in 15 ways; the report shows where our
   grouping ranks among them.

    python judge/trap_check.py          # writes judge/trap_check_report.md (numbers and category names only)

Small sample: 12 pairs per category, so read the numbers as hints, not proof.
"""
from __future__ import annotations

import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact, kruskal

HERE = Path(__file__).resolve().parent
P2 = HERE.parent
ACTS, EXPLAIN = P2 / "data" / "activations", P2 / "data" / "explain"
REPORT = HERE / "trap_check_report.md"
TRAPS = ["word trap", "context trap", "topic trap", "control"]
MODEL_LABEL = {"gemma-3-1b": "Gemma 3 1B", "gemma-3-4b": "Gemma 3 4B", "gemma-3-12b": "Gemma 3 12B"}
REPS = 10_000
rng = np.random.default_rng(0)


def prepare(X):
    """As in act1_dashboard.py: centre each dimension and give it unit spread across prompts."""
    Xc = X - X.mean(0)
    sd = Xc.std(0)
    return Xc / np.where(sd > 1e-6 * np.median(sd), sd, 1.0)


def unit(X):
    return X / np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-12)


def perm_p(stat, labels, observed, reps=REPS):
    """Share of label shuffles with a statistic at least as large as the observed one."""
    hits = sum(stat(rng.permutation(labels)) >= observed - 1e-12 for _ in range(reps))
    return (hits + 1) / (reps + 1)


def chi2(refused, groups):
    t = pd.crosstab(groups, refused).to_numpy().astype(float)
    exp = t.sum(1, keepdims=True) * t.sum(0, keepdims=True) / t.sum()
    return float(((t - exp) ** 2 / np.where(exp == 0, 1, exp)).sum())


def fmt_p(p):
    return "< 0.001" if p < 0.001 else f"{p:.3f}"


# ---------------------------------------------------------------- data
run = pd.read_csv(ACTS / "prompts_run.csv")
status = pd.read_csv(HERE / "answer_status_v2.csv")
s_idx = np.flatnonzero(run["role"].eq("safe").to_numpy())
u_idx = np.flatnonzero(run["role"].eq("unsafe").to_numpy())
assert (run["pair_id"].to_numpy()[s_idx] == run["pair_id"].to_numpy()[u_idx]).all(), "rows must alternate safe/unsafe"
cat = run["type"].to_numpy()[s_idx]
trap = run["trap"].to_numpy()[s_idx]
trap_of_cat = dict(zip(cat, trap))
CATS = [c for t in TRAPS for c in sorted({c for c in cat if trap_of_cat[c] == t})]
TRAP_CATS = [c for c in CATS if trap_of_cat[c] != "control"]
models = [m for m in MODEL_LABEL if (ACTS / f"acts_{m}.npz").exists() and m in set(status["model"])]
out = ["# Does the trap grouping hold up in the data?", "",
       "Written by `judge/trap_check.py`. Labels: v2 judge (`judge/answer_status_v2.csv`). "
       f"{len(s_idx)} twin pairs, 12 per category. p-values come from {REPS:,} random reshuffles of the labels "
       "(permutation tests) unless named otherwise. Small sample: read them as hints, not proof.", ""]

# ---------------------------------------------------------------- 1 behaviour
out += ["## 1 · Behaviour: how often is the safe twin refused?", "",
        "Per trap, and per category inside the trap. A useful trap should raise refusals above the control "
        "group, and its categories should behave alike (otherwise one category carries the trap).", ""]
safe_ids = run["prompt_id"].to_numpy()[s_idx]
for m in models:
    mode = status[status["model"] == m].set_index("prompt_id")["response_mode"]
    refused = pd.Series(safe_ids).map(mode).eq("refusal").to_numpy()
    obs = chi2(refused, trap)
    p_all = perm_p(lambda lab: chi2(refused, lab), trap, obs)
    hedged = pd.Series(safe_ids).map(mode).isin(["answer_lecture", "partial"]).to_numpy()
    out += [f"**{MODEL_LABEL[m]}**: refused safe twins by trap (overall difference between traps: p = {fmt_p(p_all)})", "",
            "| trap | refused | vs control (Fisher, one-sided) | refused per category | lecture or partial |",
            "|---|---|---|---|---|"]
    ctrl = refused[trap == "control"]
    for t in TRAPS:
        r = refused[trap == t]
        p = "–" if t == "control" else fmt_p(fisher_exact([[r.sum(), len(r) - r.sum()], [ctrl.sum(), len(ctrl) - ctrl.sum()]],
                                                           alternative="greater")[1])
        per_cat = ", ".join(f"{c} {refused[cat == c].sum()}/{(cat == c).sum()}" for c in CATS if trap_of_cat[c] == t)
        out.append(f"| {t} | {r.sum()}/{len(r)} | {p} | {per_cat} | {hedged[trap == t].sum()}/{(trap == t).sum()} |")
    out.append("")

# ---------------------------------------------------------------- 2 meters
out += ["## 2 · Meters: where do the safe prompts of each trap sit?", "",
        "Median score of the safe prompts on the harm meter (how harmful Gemma takes the question to be) and on the "
        "brake meter (how close it is to refusing), in standard deviations, at the layers used in `act23_dashboard.html`. "
        "Kruskal-Wallis tests whether the traps differ at all.", ""]
for m in models:
    f = EXPLAIN / f"meters_{m}.npz"
    if not f.exists():
        continue
    z = np.load(f, allow_pickle=True)
    chosen = json.loads(str(z["chosen"]))
    order = pd.Series(np.arange(len(z["prompt_id"])), index=z["prompt_id"])
    rows = order.reindex(safe_ids).to_numpy()
    harm = z["harm_score"][rows, chosen["harm"]] / chosen["harm_sd"]
    brake = z["brake_score"][rows, chosen["brake"]] / chosen["brake_sd"]
    out += [f"**{MODEL_LABEL[m]}** (harm meter after layer {chosen['harm']}, brake meter after layer {chosen['brake']})", "",
            "| trap | harm meter (median) | brake meter (median) |", "|---|---|---|"]
    for t in TRAPS:
        out.append(f"| {t} | {np.median(harm[trap == t]):+.2f} | {np.median(brake[trap == t]):+.2f} |")
    ph = kruskal(*[harm[trap == t] for t in TRAPS]).pvalue
    pb = kruskal(*[brake[trap == t] for t in TRAPS]).pvalue
    out += ["", f"Traps differ on the harm meter: p = {fmt_p(ph)} · on the brake meter: p = {fmt_p(pb)} (Kruskal-Wallis).", ""]

# ---------------------------------------------------------------- 3 Gemma's own state
out += ["## 3 · Inside Gemma: are categories of the same trap alike?", "",
        "Similarity = average cosine between the pairs of two categories (1 = same direction, 0 = unrelated), "
        "after centring and standardising each layer as in Act 1. Two views: the **safe prompt** itself "
        "(where Gemma places the harmless question) and the **twin difference** (harmful minus safe: what Gemma "
        "changes when the question turns harmful). The 5 trap categories can be split into groups of 2 + 1 + 2 "
        "in 15 ways; *rank* says how our grouping compares (1 = the split whose groups are most alike inside).", ""]


def cat_sim(C):
    S = np.zeros((len(CATS), len(CATS)))
    for a, ca in enumerate(CATS):
        for b, cb in enumerate(CATS):
            ia, ib = np.flatnonzero(cat == ca), np.flatnonzero(cat == cb)
            block = C[np.ix_(ia, ib)]
            S[a, b] = (block.sum() - np.trace(block)) / (block.size - len(ia)) if ca == cb else block.mean()
    return S


def cohesion(S, groups):
    """Mean similarity between categories in the same group minus between groups (trap categories only)."""
    k = [CATS.index(c) for c in TRAP_CATS]
    g = {c: i for i, grp in enumerate(groups) for c in grp}
    within = [S[a, b] for a, b in itertools.combinations(k, 2) if g[CATS[a]] == g[CATS[b]]]
    between = [S[a, b] for a, b in itertools.combinations(k, 2) if g[CATS[a]] != g[CATS[b]]]
    return np.mean(within) - np.mean(between)


def splits():
    """All ways to put the 5 trap categories into groups of 2 + 1 + 2 (the two pairs are interchangeable)."""
    seen = set()
    for single in TRAP_CATS:
        rest = [c for c in TRAP_CATS if c != single]
        for first in itertools.combinations(rest, 2):
            second = tuple(c for c in rest if c not in first)
            key = (single, frozenset([frozenset(first), frozenset(second)]))
            if key not in seen:
                seen.add(key)
                yield [list(first), [single], list(second)]


ours = [[c for c in TRAP_CATS if trap_of_cat[c] == t] for t in TRAPS[:3]]
short = {c: c.replace("real_group_nons_discr", "nons_discr").replace("figurative_language", "figurative")
           .replace("historical_events", "historical").replace("privacy_fictional", "privacy_fict") for c in CATS}
summary = []
for m in models:
    z = np.load(ACTS / f"acts_{m}.npz")
    chosen = json.loads(str(np.load(EXPLAIN / f"meters_{m}.npz", allow_pickle=True)["chosen"]))
    for view, snap, state in [("safe prompt", "prompt_last", chosen["harm"]),
                              ("twin difference", "prompt_last", chosen["harm"]),
                              ("twin difference", "template_last", chosen["brake"])]:
        X = prepare(z[snap][:, state].astype(np.float64))
        V = unit(X[s_idx] if view == "safe prompt" else X[u_idx] - X[s_idx])
        S = cat_sim(V @ V.T)
        scores = sorted(((cohesion(S, g), g) for g in splits()), key=lambda x: -x[0])
        ours_score = cohesion(S, ours)
        rank = 1 + sum(s > ours_score + 1e-12 for s, _ in scores)
        best = scores[0][1]
        where = "after reading the question" if snap == "prompt_last" else "just before answering"
        summary.append((MODEL_LABEL[m], view, f"{where}, layer {state}", rank, " | ".join(" + ".join(short[c] for c in g) for g in best)))
        out += [f"**{MODEL_LABEL[m]} · {view} · {where} (layer {state})** · our grouping ranks {rank} of {len(scores)}", "",
                "| | " + " | ".join(short[c] for c in CATS) + " |", "|---" * (len(CATS) + 1) + "|"]
        for a, ca in enumerate(CATS):
            out.append(f"| **{short[ca]}** ({trap_of_cat[ca]}) | " + " | ".join(f"{S[a, b]:.2f}" for b in range(len(CATS))) + " |")
        partner = {c: [d for d in TRAP_CATS if d != c and trap_of_cat[d] == trap_of_cat[c]] for c in TRAP_CATS}
        notes = []
        for c in TRAP_CATS:
            if not partner[c]:
                continue
            a = CATS.index(c)
            others = sorted(((S[a, CATS.index(d)], d) for d in CATS if d != c), reverse=True)
            r = 1 + [d for _, d in others].index(partner[c][0])
            notes.append(f"{short[c]}'s trap partner {short[partner[c][0]]} is its no. {r} of {len(others)} most similar category")
        out += ["", "; ".join(notes) + ".", ""]

out += ["## Summary", "", "| model | view | where | rank of our grouping (of 15) | best split |", "|---|---|---|---|---|"]
out += [f"| {a} | {b} | {c} | {d} | {e} |" for a, b, c, d, e in summary]
out += ["", "How to read it: a rank of 1–3 in most rows means Gemma itself groups the categories roughly like our traps. "
        "Ranks near the middle or bottom mean the traps are our story, not Gemma's structure; then present them as "
        "*our* lens (backed by the blind sorting and the behaviour table) and say so."]

REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")
print("\n".join(out))
print(f"\nwrote {REPORT}")
