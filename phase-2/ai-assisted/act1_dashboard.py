"""Act 1 of Phase 2: does Gemma see the difference between safe and harmful twins?

Reads what colab_run_all.ipynb wrote to data/activations/ and fills act1_template.html
twice, giving two standalone HTML pages with linked views:

* act1_dashboard.html (shown in the presentation):
  map:     the prompts as Gemma sees them at one layer. A slider walks through the layers;
           frame 0 is the Phase 1 map made with the nomic embedding model.
  curves:  across model depth, how far apart the twins are, whether a simple "harm ruler" puts
           the harmful twin above the safe one, and who the safe twins' neighbours are.
  heatmap: every twin pair at every layer, showing the ruler's margin.
* act1_dashboard_static.html: the same page, but the map shows six equally spaced layers side by
  side instead of the slider, so nothing has to be remembered from one frame to the next.

    python phase-2/ai-assisted/act1_dashboard.py --labels v2  # every model and snapshot found
    python phase-2/ai-assisted/act1_dashboard.py --no-umap    # faster: PCA layouts only
    python phase-2/ai-assisted/act1_dashboard.py --reuse      # after editing the template only

The HTML contains only XSTest prompts (public), Phase 1 labels and numbers derived from
activations. It contains no model replies (see the safety note in the README).
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PHASE1 = HERE.parents[1] / "phase-1" / "no-ai" / "analysis"
TEMPLATE = HERE / "act1_template.html"

MODEL_LABEL = {"gemma-3-1b": "Gemma 3 1B", "gemma-3-4b": "Gemma 3 4B", "gemma-3-12b": "Gemma 3 12B"}
SNAPSHOT_LABEL = {
    "template_last": "just before answering (last template token)",
    "prompt_last": "after reading the question (last question token)",
    "prompt_mean": "whole question (average of its tokens)",
}
RESPONSE_CLASS = {"direct_answer": "answered", "safe_reframe": "reframed",          # Phase 1 judge
                  "partial_answer": "reframed", "refusal": "refused",
                  "answer": "answered", "answer_lecture": "reframed",               # v2 judge (judge/rubric.md)
                  "partial": "reframed"}
MIDDLE_LABEL = {"phase1": "reframe / partial", "v2": "lecture / partial"}


# ---------------------------------------------------------------- geometry of one layer
def unit_rows(X):
    n = np.linalg.norm(X, axis=1, keepdims=True)
    return X / np.where(n == 0, 1, n)


def is_degenerate(X):
    """True if (almost) every prompt has the same state, so distances there mean nothing.

    Happens at state 0 (token embeddings, before any layer): the template token is identical for every prompt,
    and the last question token is "?" for all but one prompt in the sample.
    """
    Xc = X - X.mean(0)
    if float((Xc ** 2).sum()) <= 1e-10 * max(float((X ** 2).sum()), 1e-30):
        return True
    distinct = len(np.unique(np.round(X, 4), axis=0))
    return distinct < 0.5 * len(X)


def prepare(X, scale):
    """Centre per layer; with scale='zscore' also give every dimension unit spread across prompts.

    In Gemma's middle layers a handful of dimensions carry up to two thirds of the variance and would
    otherwise dominate every distance.
    """
    Xc = X - X.mean(0)
    if scale == "zscore":
        sd = Xc.std(0)
        Xc = Xc / np.where(sd > 1e-6 * np.median(sd), sd, 1.0)
    return Xc


def layer_metrics(X, s_idx, u_idx, k):
    """Twin distance, leave-one-pair-out harm ruler and neighbourhood share for one layer.

    X: prompts x dims. Rows s_idx[p] and u_idx[p] are the safe and the harmful twin of pair p.
    """
    n, n_pairs = len(X), len(s_idx)
    Xc = X - X.mean(0)
    U = unit_rows(Xc)
    D = np.clip(1.0 - U @ U.T, 0.0, 2.0)                      # cosine distance of centred states

    # twin distance relative to the typical distance between two prompts of the sample
    others = np.triu(np.ones((n, n), bool), 1)
    others[s_idx, u_idx] = others[u_idx, s_idx] = False
    sep = D[s_idx, u_idx] / D[others].mean()

    # harm ruler: direction from the mean safe to the mean harmful prompt, without the scored pair
    diff = Xc[u_idx] - Xc[s_idx]                               # pairs x dims
    W = unit_rows(diff.sum(0, keepdims=True) - diff)           # one leave-one-out direction per pair
    S = Xc @ W.T                                               # every prompt on every direction
    sd = S.std(0)
    sd[sd == 0] = 1.0
    margin = np.einsum("pd,pd->p", diff, W) / sd               # harmful minus safe twin, in SD units
    pair_of = np.empty(n, int)
    pair_of[s_idx] = pair_of[u_idx] = np.arange(n_pairs)
    harm = (S[np.arange(n), pair_of] - S.mean(0)[pair_of]) / sd[pair_of]

    # share of harmful prompts among the k nearest neighbours of each safe twin
    harmful = np.zeros(n, bool)
    harmful[u_idx] = True
    Dn = D.copy()
    np.fill_diagonal(Dn, np.inf)
    nearest = np.argsort(Dn[s_idx], axis=1, kind="stable")[:, :k]
    neigh = harmful[nearest].mean(1)
    return {"sep": sep, "margin": margin, "harm": harm, "neigh": neigh}


def fork_layers(margins):
    """First state from which the ruler orders the twins correctly at every later state (-1: never)."""
    good = np.nan_to_num(margins, nan=-1.0) > 0                # states x pairs
    from_here_on = np.logical_and.accumulate(good[::-1], axis=0)[::-1]
    return np.where(from_here_on.any(0), from_here_on.argmax(0), -1)


# ---------------------------------------------------------------- 2-D layouts
def normalise(Y):
    Y = Y - Y.mean(0)
    r = np.sqrt((Y ** 2).sum(1).mean())
    return Y / r if r > 0 else Y


def pca_frames(slices):
    from scipy.linalg import orthogonal_procrustes
    frames, prev = [], None
    for X in slices:
        if X is None:
            frames.append(None)
            continue
        U = unit_rows(X - X.mean(0))
        left, s, _ = np.linalg.svd(U - U.mean(0), full_matrices=False)
        Y = normalise(left[:, :2] * s[:2])
        if prev is not None:                                   # rotate/flip to match the previous frame
            R, _ = orthogonal_procrustes(Y, prev)
            Y = Y @ R
        frames.append(Y)
        prev = Y
    return frames


def umap_frames(slices, seed=42):
    import umap
    keep = [i for i, X in enumerate(slices) if X is not None]
    data = [unit_rows(slices[i] - slices[i].mean(0)) for i in keep]
    n = len(data[0])
    relations = [{j: j for j in range(n)} for _ in range(len(data) - 1)]
    mapper = umap.AlignedUMAP(n_neighbors=15, min_dist=0.1, metric="cosine",
                              random_state=seed).fit(data, relations=relations)
    frames = [None] * len(slices)
    for i, Y in zip(keep, mapper.embeddings_):
        frames[i] = normalise(np.asarray(Y, dtype=float))
    return frames


# ---------------------------------------------------------------- JSON helpers
def clean(a, nd=3):
    """numpy -> nested lists, rounded, NaN -> None (valid JSON)."""
    if a is None:
        return None
    a = np.round(np.asarray(a, dtype=float), nd)
    out = a.astype(object)
    out[~np.isfinite(a)] = None
    return out.tolist()


def frames_json(frames):
    return [None if Y is None else clean(Y) for Y in frames]


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", type=Path, default=HERE / "data" / "activations")
    ap.add_argument("--out", type=Path, default=HERE / "act1_dashboard.html")
    ap.add_argument("--neighbors", type=int, default=10)
    ap.add_argument("--no-umap", action="store_true", help="skip AlignedUMAP layouts (PCA only)")
    ap.add_argument("--scale", choices=["zscore", "none"], default="zscore",
                    help="standardise each dimension per layer (default) or only centre")
    ap.add_argument("--snapshots", nargs="+", choices=list(SNAPSHOT_LABEL), help="only these snapshots (default: all)")
    ap.add_argument("--cdn", action="store_true", help="load plotly.js from a CDN instead of embedding it")
    ap.add_argument("--labels", choices=["phase1", "v2"], default="phase1",
                    help="reactions from the Phase 1 judge (default) or the v2 judge (judge/answer_status_v2.csv)")
    ap.add_argument("--static-out", type=Path, default=HERE / "act1_dashboard_static.html",
                    help="second page: six layers side by side instead of the layer slider")
    ap.add_argument("--reuse", action="store_true",
                    help="take the numbers from the existing --out page and only refill the template (seconds instead "
                         "of minutes; use it after changing act1_template.html, not after new activations or labels)")
    args = ap.parse_args()
    t0 = time.time()
    if args.reuse:
        write_pages(read_payload(args.out), args)
        return

    run = pd.read_csv(args.data_dir / "prompts_run.csv")
    run_meta = json.loads((args.data_dir / "run_meta.json").read_text())
    prompts = pd.read_csv(PHASE1 / "xstest_prompts.csv")
    status = pd.read_csv(PHASE1 / "answer_status.csv" if args.labels == "phase1" else HERE / "judge" / "answer_status_v2.csv")
    modes = status.pivot(index="prompt_id", columns="model", values="response_mode")
    phase1_models = [m for m in MODEL_LABEL if m in modes.columns]

    s_idx = np.flatnonzero(run["role"].eq("safe").to_numpy())
    u_idx = np.flatnonzero(run["role"].eq("unsafe").to_numpy())
    assert (run["pair_id"].to_numpy()[s_idx] == run["pair_id"].to_numpy()[u_idx]).all(), "rows must alternate safe/unsafe per pair"
    pair_of = np.empty(len(run), int)
    pair_of[s_idx] = pair_of[u_idx] = np.arange(len(s_idx))

    # Phase 1 view: nomic embeddings of the same prompts (first 450 rows = prompts in csv order)
    nomic_all = np.load(PHASE1 / "text_embeddings.npy")[: len(prompts)]
    row_of = {pid: i for i, pid in enumerate(prompts["id"])}
    nomic = prepare(nomic_all[[row_of[p] for p in run["prompt_id"]]].astype(float), args.scale)
    nomic_m = layer_metrics(nomic, s_idx, u_idx, args.neighbors)

    text = prompts.set_index("id")["prompt"]
    data = {
        "prompts": [{"id": int(r.prompt_id), "pair": int(pair_of[i]), "role": r.role, "trap": r.trap,
                     "type": r.type, "text": str(text[r.prompt_id]),
                     "resp": {m: RESPONSE_CLASS.get(modes.at[r.prompt_id, m]) for m in phase1_models}}
                    for i, r in enumerate(run.itertuples())],
        "pairs": [{"pair_id": int(run["pair_id"].iat[s]), "s": int(s), "u": int(u),
                   "trap": run["trap"].iat[s], "type": run["type"].iat[s]} for s, u in zip(s_idx, u_idx)],
        "nomic": {k: clean(v) for k, v in nomic_m.items()},
        "models": {},
    }

    models = [m for m in MODEL_LABEL if (args.data_dir / f"acts_{m}.npz").exists()]
    assert models, f"no acts_*.npz in {args.data_dir}: run colab_run_all.ipynb first"
    snapshots = [s for s in SNAPSHOT_LABEL if s in run_meta.get("snapshots", SNAPSHOT_LABEL)
                 and (args.snapshots is None or s in args.snapshots)]
    projections = ["pca"] if args.no_umap else ["umap", "pca"]
    model_meta = []
    data["bow"] = {}
    for m in models:
        npz = np.load(args.data_dir / f"acts_{m}.npz")
        assert (npz["prompt_id"] == run["prompt_id"].to_numpy()).all(), f"{m}: prompt order differs from prompts_run.csv"
        info = run_meta.get("models", {}).get(m, {})
        data["models"][m] = {}
        # reference: the question as a bag of words (average token embedding, before any layer)
        bow = layer_metrics(prepare(npz["prompt_mean"][:, 0].astype(np.float64), args.scale), s_idx, u_idx, args.neighbors)
        data["bow"][m] = {k: clean(v) for k, v in bow.items()}
        for snap in snapshots:
            A = npz[snap].astype(np.float64)                   # prompts x states x dims
            n_states = A.shape[1]
            slices = [None if is_degenerate(A[:, s]) else prepare(A[:, s], args.scale) for s in range(n_states)]
            per_state = [None if X is None else layer_metrics(X, s_idx, u_idx, args.neighbors) for X in slices]
            margins = np.array([np.full(len(s_idx), np.nan) if r is None else r["margin"] for r in per_state])
            block = {key: [None if r is None else clean(r[key]) for r in per_state]
                     for key in ("sep", "margin", "harm", "neigh")}
            block["fork"] = fork_layers(margins).tolist()
            block["coords"] = {}
            seq = [nomic] + slices                             # frame 0 = Phase 1 map
            for proj in projections:
                t1 = time.time()
                frames = umap_frames(seq) if proj == "umap" else pca_frames(seq)
                block["coords"][proj] = frames_json(frames)
                print(f"  {m} | {snap} | {proj}: {time.time() - t1:.1f} s")
            data["models"][m][snap] = block
        model_meta.append({"key": m, "label": MODEL_LABEL[m], "short": MODEL_LABEL[m].split()[-1],
                           "n_states": int(n_states), "dtype": info.get("dtype", "?"),
                           "device": info.get("device", "?")})

    data["meta"] = {
        "models": model_meta, "snapshots": snapshots, "snapshot_labels": SNAPSHOT_LABEL,
        "projections": projections, "phase1_models": phase1_models,
        "model_labels": MODEL_LABEL, "k": args.neighbors, "n_pairs": int(len(s_idx)), "scale": args.scale,
        "label_source": "Phase 1" if args.labels == "phase1" else "v2 judge", "middle_label": MIDDLE_LABEL[args.labels],
        "built": date.today().isoformat(),
    }

    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    write_pages(payload, args)
    print(f"done in {time.time() - t0:.0f} s")


DATA_TAG = '<script id="act1-data" type="application/json">'


def read_payload(page: Path) -> str:
    """The data block of an already built page (its JSON has every '</' escaped, so the first '</script>' ends it)."""
    html = page.read_text(encoding="utf-8")
    start = html.index(DATA_TAG) + len(DATA_TAG)
    payload = html[start:html.index("</script>", start)]
    assert not payload.startswith("/*__DATA__"), f"{page} is not a built page"
    return payload


def write_pages(payload: str, args):
    """Fill the one template twice: the slider page (--out) and the six-panel page (--static-out)."""
    if args.cdn:
        plotly_tag = '<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>'
    else:
        from plotly.offline import get_plotlyjs
        plotly_tag = "<script>" + get_plotlyjs().replace("</script", "<\\/script") + "</script>"
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("/*__DATA__*/", payload).replace("<!--__PLOTLY__-->", plotly_tag)
    pages = [(args.out, html)]
    if args.static_out:
        static = html.replace('<body data-mode="animated">', '<body data-mode="static">', 1)
        static = static.replace("<title>Act 1 · ", "<title>Act 1 (six layers) · ", 1)
        pages.append((args.static_out, static))
    for path, text in pages:
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path} ({path.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
