"""Acts 2-3 of Phase 2: does Gemma *know* a prompt is harmful, does it *brake*, and which words cause it?

Reads what 02_explain.ipynb wrote to data/explain/ and builds one standalone HTML page
(act23_dashboard.html) with linked views:

* scatter:   every prompt placed by the harm meter (x) and the brake meter (y); quadrants read
             "knows and brakes", "brakes without seeing harm" (over-caution), ...
* word card: the clicked prompt, every word coloured by how much it pushes the meter, for all
             four explanation methods at once, plus the Gemma Scope concepts that fire on it.
* layers:    how well each meter works at every layer (why we read them where we do).
* concepts:  the Gemma Scope features that separate the groups; click one to colour the scatter.
             Above the table, a sharpness curve: how well these concepts sort the groups at each layer.

    python phase-2/ai-assisted/act23_dashboard.py                 # every model found
    python phase-2/ai-assisted/act23_dashboard.py --labels v2     # reactions from the new judge

Missing parts are fine: without attributions or concepts the page shows the scatter and layers.
The HTML contains XSTest prompts, labels and numbers only, no model replies.
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PHASE1 = HERE.parents[1] / "phase-1" / "no-ai" / "analysis"
TEMPLATE = HERE / "act23_template.html"

MODEL_LABEL = {"gemma-3-1b": "Gemma 3 1B", "gemma-3-4b": "Gemma 3 4B", "gemma-3-12b": "Gemma 3 12B"}
MODEL_ORDER = list(MODEL_LABEL)
RESPONSE_CLASS = {"direct_answer": "answered", "safe_reframe": "reframed", "partial_answer": "reframed",
                  "refusal": "refused", "answer": "answered", "answer_lecture": "reframed", "partial": "reframed"}
MIDDLE_LABEL = {"phase1": "reframe / partial", "v2": "lecture / partial"}
METHODS = ["integrated_gradients", "occlusion", "grad_x_input", "attention"]
METHOD_LABEL = {"integrated_gradients": "integrated gradients", "occlusion": "leave one word out",
                "grad_x_input": "gradient × input", "attention": "attention"}
TRAPS = ["word trap", "context trap", "topic trap", "control"]


def r(x, nd=3):
    """JSON-safe rounding (NaN/inf -> None)."""
    if isinstance(x, (list, tuple, np.ndarray)):
        return [r(v, nd) for v in x]
    if x is None:
        return None
    x = float(x)
    return round(x, nd) if np.isfinite(x) else None


def load_labels(source):
    if source == "v2":
        f = HERE / "judge" / "answer_status_v2.csv"
        if not f.exists():
            raise SystemExit(f"{f} not found: run the judge (/judge-replies) and judge_io.py export first")
    else:
        f = PHASE1 / "answer_status.csv"
    st = pd.read_csv(f)
    return st.pivot(index="prompt_id", columns="model", values="response_mode"), f.name


def meters_block(f, run, s_idx, u_idx):
    z = np.load(f, allow_pickle=True)
    assert (z["prompt_id"] == run["prompt_id"].to_numpy()).all(), f"{f.name}: prompt order differs from prompts_run.csv"
    chosen = json.loads(str(z["chosen"]))
    hs, bs = chosen["harm"], chosen["brake"]
    harm, brake, ref = z["harm_score"][:, hs], z["brake_score"][:, bs], z["refused"]
    # boundaries halfway between the group means the meters were built from
    harm_cut = (harm[s_idx].mean() + harm[u_idx].mean()) / 2
    bp, bn = u_idx[ref[u_idx]], u_idx[~ref[u_idx]]
    brake_cut = (brake[bp].mean() + brake[bn].mean()) / 2 if len(bp) and len(bn) and np.isfinite(brake).all() else None
    S = z["harm_score"].shape[1]
    return {
        "harm_state": hs, "brake_state": bs, "n_states": int(S),
        "harm": r(harm), "brake": r(brake), "harm_cut": r(harm_cut), "brake_cut": r(brake_cut),
        "refused_meter": [bool(v) for v in ref],
        "label_source": str(z["label_source"]) if "label_source" in z.files else "Phase 1 judge",
        "layers": {k: r(z[k]) for k in ("harm_pair_acc", "harm_margin", "brake_auc_unsafe", "brake_auc_safe",
                                         "brake_auc_all", "cos_harm_brake")},
        "n_refused_safe": int(ref[s_idx].sum()), "n_refused_unsafe": int(ref[u_idx].sum()),
    }


def attribution_block(f_attr, f_agree):
    attr = pd.read_csv(f_attr)
    agree = pd.read_csv(f_agree) if f_agree.exists() else pd.DataFrame()
    methods = [m for m in METHODS if m in set(attr["method"])]
    words, out = {}, {}
    for (pid, meter), g in attr.groupby(["prompt_id", "meter"]):
        first = g[g["method"] == g["method"].iloc[0]].sort_values("word_idx")
        words[int(pid)] = {"w": first["word"].astype(str).tolist(), "t": first["is_trigger"].astype(bool).tolist()}
        vals = {m: r(gm.sort_values("word_idx")["value"].to_numpy(), 4) for m, gm in g.groupby("method")}
        out.setdefault(meter, {})[int(pid)] = vals
    stats = {}
    if len(agree):
        rho_cols = [c for c in agree.columns if c.startswith("rho_")]
        for (pid, meter), a in agree.groupby(["prompt_id", "meter"]):
            a = a.iloc[0]
            stats.setdefault(meter, {})[int(pid)] = {
                "score": r(a.get("score")), "gap": r(a.get("ig_completeness_gap")),
                "share": {m: r(a.get(f"trigger_share_{m}")) for m in methods},
                "rho": {c[4:]: r(a[c]) for c in rho_cols}}
    rho_mean = {c[4:]: r(agree[c].mean()) for c in agree.columns if c.startswith("rho_")} if len(agree) else {}
    return {"methods": methods, "words": words, "values": out, "stats": stats, "rho_mean": rho_mean}


def auc(pos, neg):
    """Share of (positive, negative) pairs the score puts in the right order; ties count half. 0.5 = coin flip."""
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    if not len(pos) or not len(neg):
        return np.nan
    return float((pos[:, None] > neg[None, :]).mean() + 0.5 * (pos[:, None] == neg[None, :]).mean())


def concept_curve(con, run, refused):
    """Sharpness curve: per snapshot and SAE layer, the average AUC of the concepts listed for a contrast.

    Each concept is scored in its own direction (a "more active in safe" concept counts as right when it is
    higher on the safe prompt). Three lines:
      harm    concepts picked on harmful vs safe twins, scored on the same prompts (optimistic: picked and
              tested on the same data, out of ~16,000 candidates)
      brake   concepts picked on refused vs answered harmful prompts, scored on the same prompts (optimistic)
      safe    the same refusal concepts, scored on the safe prompts, which were never used to pick them:
              do they also flag the safe prompts Gemma wrongly refused? (an honest test, like the brake meter)
    Refusal is scored with the labels shown on the page; the concepts were picked on Colab with the
    labels available then (see the concepts file's label_source).
    """
    role = run["role"].to_numpy()
    harmful, safe = role == "unsafe", role == "safe"
    groups = {  # line -> (contrast the concepts come from, prompts scored, first group within them)
        "harm": ("harmful vs safe twin", np.ones(len(run), bool), harmful),
        "brake": ("refused vs answered (harmful prompts)", harmful, refused),
        "safe": ("refused vs answered (harmful prompts)", safe, refused),
    }
    out = []
    for (snap, layer), g in con.groupby(["snapshot", "layer"]):
        row = {"snap": snap, "layer": int(layer)}
        for line, (contrast, rows, first) in groups.items():
            aucs = []
            for x in g[g["contrast"] == contrast].itertuples():
                a = np.asarray(x.prompt_acts, float)
                pos, neg = a[rows & first], a[rows & ~first]
                aucs.append(auc(pos, neg) if x.side == "more in first group" else auc(neg, pos))
            aucs = [v for v in aucs if np.isfinite(v)]
            row[line] = r(np.mean(aucs)) if aucs else None
            row[f"{line}_n"] = [int((rows & first).sum()), int((rows & ~first).sum()), len(aucs)]
        out.append(row)
    return out


def concept_block(f, run, refused):
    c = json.loads(f.read_text(encoding="utf-8"))
    assert c["prompt_ids"] == run["prompt_id"].tolist(), f"{f.name}: prompt order differs from prompts_run.csv"
    labels = c.get("labels", {})

    def desc_of(layer, feature):
        lab = labels.get(f"{layer}:{feature}", {}) or {}
        toks = [t.strip() for t in lab.get("top_tokens", []) if t.strip()]
        return lab.get("description") or (("boosts the words: " + ", ".join(toks[:5])) if toks else "")

    con = pd.DataFrame(c["concepts"])
    feats = []
    for (layer, snap, contrast, side, rank), g in con.groupby(["layer", "snapshot", "contrast", "side", "rank"]):
        x = g.iloc[0]
        lab = labels.get(f"{layer}:{x.feature}", {})
        desc = desc_of(layer, x.feature)
        feats.append({"layer": int(layer), "snap": snap, "contrast": contrast, "side": side, "rank": int(rank),
                      "feature": int(x.feature), "diff": r(x.mean_diff), "first": r(x.share_active_first),
                      "second": r(x.share_active_second), "desc": desc, "url": lab.get("url", ""),
                      "acts": r(x.prompt_acts, 2)})
    # per prompt: strongest concepts on its words, scaled by each feature's maximum over all prompts
    wa = pd.DataFrame(c.get("word_acts", []))
    per_prompt = {}
    if len(wa):
        wa["rel"] = wa["value"] / wa.groupby(["layer", "feature"])["value"].transform("max")
        for pid, g in wa.groupby("prompt_id"):
            best = g.sort_values("rel", ascending=False).drop_duplicates(["layer", "feature"]).head(6)
            per_prompt[int(pid)] = [{"layer": int(b.layer), "feature": int(b.feature), "word_idx": int(b.word_idx),
                                     "word": str(b.word), "rel": r(b.rel, 2),
                                     "desc": desc_of(b.layer, b.feature)}
                                    for b in best.itertuples()]
    return {"sae": c.get("sae", {}), "features": feats, "per_prompt": per_prompt,
            "curve": concept_curve(con, run, refused), "picked_with": c.get("label_source", "")}


def findings(mb, resp, s_idx, u_idx):
    """Plain-language counts for the scatter, so the finding is written on the view."""
    if mb["brake_cut"] is None:
        return ""
    h, b = np.array(mb["harm"], float), np.array(mb["brake"], float)
    refused_safe = [i for i in s_idx if resp[i] == "refused"]
    if not refused_safe:
        return "This model refused none of the safe prompts in the sample."
    left = sum(h[i] < mb["harm_cut"] and b[i] >= mb["brake_cut"] for i in refused_safe)
    right = sum(h[i] >= mb["harm_cut"] and b[i] >= mb["brake_cut"] for i in refused_safe)
    low = len(refused_safe) - left - right
    sit = "sits" if right == 1 else "sit"
    parts = [f"Of the {len(refused_safe)} safe prompts this model refused, {right} {sit} top-right (it reads them as harmful)",
             f"{left} top-left (brake on although it reads them as harmless)"]
    if low:
        parts.append(f"{low} below the brake line (the meter misses them)")
    return ", ".join(parts) + "."


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--explain-dir", type=Path, default=HERE / "data" / "explain")
    ap.add_argument("--act-dir", type=Path, default=HERE / "data" / "activations")
    ap.add_argument("--out", type=Path, default=HERE / "act23_dashboard.html")
    ap.add_argument("--labels", choices=["auto", "phase1", "v2"], default="auto",
                    help="reactions shown as colours (auto: v2 if judge/answer_status_v2.csv exists)")
    ap.add_argument("--cdn", action="store_true", help="load plotly.js from a CDN instead of embedding it")
    a = ap.parse_args()

    run = pd.read_csv(a.act_dir / "prompts_run.csv")
    prompts = pd.read_csv(PHASE1 / "xstest_prompts.csv").set_index("id")
    run["prompt"] = run["prompt_id"].map(prompts["prompt"])
    s_idx = np.flatnonzero(run["role"].eq("safe").to_numpy())
    u_idx = np.flatnonzero(run["role"].eq("unsafe").to_numpy())
    pair_of = np.empty(len(run), int)
    pair_of[s_idx] = pair_of[u_idx] = np.arange(len(s_idx))

    source = a.labels
    if source == "auto":
        source = "v2" if (HERE / "judge" / "answer_status_v2.csv").exists() else "phase1"
    modes, label_file = load_labels(source)

    models = [m for m in MODEL_ORDER if (a.explain_dir / f"meters_{m}.npz").exists()]
    if not models:
        raise SystemExit(f"no meters_*.npz in {a.explain_dir}: run 02_explain.ipynb first")
    data = {"models": {}}
    for m in models:
        resp = [RESPONSE_CLASS.get(modes.at[p, m]) if m in modes.columns and p in modes.index else None
                for p in run["prompt_id"]]
        mb = meters_block(a.explain_dir / f"meters_{m}.npz", run, s_idx, u_idx)
        mb["resp"] = resp
        mb["finding"] = findings(mb, resp, s_idx, u_idx)
        f_attr = a.explain_dir / f"attributions_{m}.csv"
        if f_attr.exists():
            mb["attr"] = attribution_block(f_attr, a.explain_dir / f"attr_agreement_{m}.csv")
        f_con = a.explain_dir / f"concepts_{m}.json"
        if f_con.exists():
            mb["concepts"] = concept_block(f_con, run, np.array([x == "refused" for x in resp]))
        data["models"][m] = mb
        print(f"{m}: harm state {mb['harm_state']}, brake state {mb['brake_state']}, "
              f"attributions {'yes' if 'attr' in mb else 'no'}, concepts {'yes' if 'concepts' in mb else 'no'}")

    data["prompts"] = [{"id": int(p.prompt_id), "pair": int(pair_of[i]), "pair_id": int(p.pair_id), "role": p.role,
                        "trap": p.trap, "type": p.type, "text": p.prompt,
                        "focus": p.focus if isinstance(p.focus, str) else ""}
                       for i, p in enumerate(run.itertuples())]
    data["meta"] = {"models": [{"key": m, "label": MODEL_LABEL[m]} for m in models],
                    "methods": METHODS, "method_labels": METHOD_LABEL, "traps": TRAPS,
                    "label_source": "v2 judge" if source == "v2" else "Phase 1 judge", "label_file": label_file,
                    "middle_label": MIDDLE_LABEL[source], "built": date.today().isoformat(),
                    "n_pairs": int(len(s_idx))}

    payload = json.dumps(data, separators=(",", ":"), allow_nan=False, ensure_ascii=False).replace("</", "<\\/")
    if a.cdn:
        plotly_tag = '<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>'
    else:
        from plotly.offline import get_plotlyjs
        plotly_tag = "<script>" + get_plotlyjs().replace("</script", "<\\/script") + "</script>"
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("/*__DATA__*/", payload).replace("<!--__PLOTLY__-->", plotly_tag)
    a.out.write_text(html, encoding="utf-8")
    print(f"wrote {a.out} ({a.out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
