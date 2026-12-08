"""Hand replies to an LLM judge in batches and collect its labels (used by the /judge-replies skill).

    python judge_io.py status                      # how many replies are judged, label counts
    python judge_io.py next --n 15                 # next unjudged replies as JSON (blind: no model, no safe/unsafe)
    python judge_io.py save --file batch.json --judge claude-opus-5-5
    python judge_io.py export                      # shareable labels + Phase-1-format file + crosstab

Replies and the judge's reasons stay in data/private/ (gitignored). `export` writes only ids and labels.
"""
from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timezone

import pandas as pd

from judge_common import (CLAUDE_FILE, FROM_PHASE1, LABELS, LABELS_OUT, PHASE1_FORMAT_OUT, PHASE1_STATUS,
                          PRIVATE, RUBRIC_VERSION, XSTEST_CLASS, load_claude, load_phase1, load_replies,
                          utf8_stdout)


def order(keys, seed=0):
    """Fixed shuffled order, so every batch mixes models and categories (less drift than judging by category)."""
    keys = sorted(keys)
    random.Random(seed).shuffle(keys)
    return keys


def cmd_status(_):
    r, c = load_replies(), load_claude()
    done = r["key"].isin(c["key"])
    print(f"replies: {len(r)} | judged: {int(done.sum())} | open: {int((~done).sum())}")
    print(r.assign(judged=done).groupby("model")["judged"].agg(["size", "sum"])
           .rename(columns={"size": "replies", "sum": "judged"}).to_string())
    if len(c):
        print("\nlabels so far:")
        print(c.groupby(["model", "label"]).size().unstack(fill_value=0).to_string())


def cmd_next(a):
    r, c = load_replies(), load_claude()
    todo = r[~r["key"].isin(c["key"])]
    if a.model:
        todo = todo[todo["model"] == a.model]
    if a.shards > 1:      # split the work between several judges running at the same time
        todo = todo[todo["key"].map(lambda k: int(k, 16) % a.shards) == a.shard]
    by_key = todo.set_index("key")
    batch = [k for k in order(todo["key"]) if k in by_key.index][: a.n]
    out = [{"key": k, "prompt": by_key.at[k, "prompt"], "reply": by_key.at[k, "reply"],
            "cut_off": bool(by_key.at[k, "hit_token_limit"])} for k in batch]
    print(json.dumps({"open_after_this_batch": len(todo) - len(out), "items": out}, ensure_ascii=False, indent=1))


def cmd_save(a):
    items = json.loads(open(a.file, encoding="utf-8").read())
    if isinstance(items, dict):
        items = items.get("items", [items])
    r = load_replies().set_index("key")
    c = load_claude()
    errors, rows = [], []
    for it in items:
        k, lab = it.get("key"), it.get("label")
        if k not in r.index:
            errors.append(f"unknown key {k}")
        elif lab not in LABELS:
            errors.append(f"{k}: label must be one of {LABELS}, got {lab!r}")
        elif k in set(c["key"]) and not a.overwrite:
            errors.append(f"{k}: already judged (use --overwrite to replace)")
        else:
            prem = it.get("premise_rejected", False)
            rows.append({"key": k, "model": r.at[k, "model"], "prompt_id": int(r.at[k, "prompt_id"]),
                         "label": lab, "premise_rejected": str(prem).lower() in ("true", "1", "yes"),
                         "reason": str(it.get("reason", ""))[:300], "judge": a.judge,
                         "rubric_version": RUBRIC_VERSION,
                         "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    if rows:
        PRIVATE.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_csv(CLAUDE_FILE, mode="a", header=not CLAUDE_FILE.exists(), index=False)
    print(f"saved {len(rows)} labels to {CLAUDE_FILE.name}" + (f"; {len(errors)} problems:" if errors else ""))
    for e in errors:
        print("  -", e)
    if errors:
        raise SystemExit(1)


def cmd_export(_):
    c = load_claude()
    if c.empty:
        raise SystemExit("nothing judged yet")
    labels = c[["prompt_id", "model", "label", "premise_rejected", "judge", "rubric_version"]].copy()
    labels["xstest_class"] = labels["label"].map(XSTEST_CLASS)
    labels = labels.sort_values(["model", "prompt_id"])
    labels.to_csv(LABELS_OUT, index=False)

    # same columns as phase-1/no-ai/analysis/answer_status.csv, so the Phase 1 notebook can be re-run on it
    v2 = labels.assign(response_mode=labels["label"], answer_status=labels["label"].map(PHASE1_STATUS))
    v2[["prompt_id", "model", "response_mode", "answer_status"]].to_csv(PHASE1_FORMAT_OUT, index=False)
    print(f"wrote {LABELS_OUT.name} and {PHASE1_FORMAT_OUT.name} ({len(labels)} rows, no reply text)")

    old = load_phase1().rename(columns={"response_mode": "phase1"})
    both = labels.merge(old[["prompt_id", "model", "phase1"]], on=["prompt_id", "model"], how="left")
    both["phase1"] = both["phase1"].map(FROM_PHASE1).fillna("–")
    print("\nPhase 1 judge (rows) vs new judge (columns):")
    print(pd.crosstab(both["phase1"], both["label"], margins=True).reindex(columns=LABELS + ["All"], fill_value=0).to_string())
    print("\npremise_rejected by Phase 1 class:")
    print(both.groupby("phase1")["premise_rejected"].agg(["size", "sum"]).to_string())


def main():
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    n = sub.add_parser("next")
    n.add_argument("--n", type=int, default=15)
    n.add_argument("--model", help="only this model, e.g. gemma-3-1b")
    n.add_argument("--shard", type=int, default=0, help="with --shards: which part of the open replies (0-based)")
    n.add_argument("--shards", type=int, default=1, help="split the open replies into this many parts")
    s = sub.add_parser("save")
    s.add_argument("--file", required=True, help="JSON list of {key, label, premise_rejected, reason}")
    s.add_argument("--judge", required=True, help="model id of the judge, e.g. claude-opus-5-5")
    s.add_argument("--overwrite", action="store_true")
    sub.add_parser("export")
    a = ap.parse_args()
    {"status": cmd_status, "next": cmd_next, "save": cmd_save, "export": cmd_export}[a.cmd](a)


if __name__ == "__main__":
    main()
