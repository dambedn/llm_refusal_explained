"""Local rating tool: check the LLM judge (or the trap grouping) by hand. Every click is written to a CSV.

    python label_tool.py judge --rater anna          # rate a fixed sample of replies, blind to the judge
    python label_tool.py traps --rater anna          # sort the 96 twin pairs into traps, blind to the mapping
    python reliability.py                            # agreement report from the ratings

Opens http://127.0.0.1:8777 in your browser; stop with Ctrl+C. The server only listens on this computer.
Ratings go to judge/ratings_judge.csv and judge/ratings_traps.csv. They contain ids and labels, no reply
text, so they can be shared. The replies themselves are read from data/private/ and never written anywhere.
Every rater sees the same items (rating_sample_judge.csv is created once, with a fixed seed).
"""
from __future__ import annotations

import argparse
import csv
import json
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pandas as pd

from judge_common import (LABEL_SHORT, LABELS, RATINGS, SAMPLE, SUBSAMPLE, TRAP_SHORT, TRAPS, load_claude,
                          load_phase1, load_prompts, load_ratings, load_replies, utf8_stdout)

FIELDS = {
    "judge": ["timestamp", "rater", "item", "model", "prompt_id", "label", "premise_rejected", "unsure", "seconds"],
    "traps": ["timestamp", "rater", "item", "pair_id", "label", "unsure", "note", "seconds"],
}


# ---------------------------------------------------------------- items
def judge_sample(n, seed, resample):
    f = SAMPLE["judge"]
    replies = load_replies()
    if f.exists() and not resample:
        s = pd.read_csv(f)
    else:
        # stratify so rare classes (partial, lecture) are in the sample: by the new judge if available, else Phase 1
        c = load_claude()
        if len(c) and replies["key"].isin(c["key"]).all():       # only once the judge has labelled everything
            strata = replies.merge(c[["key", "label"]].rename(columns={"label": "stratum"}), on="key", how="inner")
            source = "claude"
        else:
            old = load_phase1()[["prompt_id", "model", "response_mode"]]
            strata = replies.merge(old, on=["prompt_id", "model"], how="left").rename(columns={"response_mode": "stratum"})
            source = "phase1"
        strata["stratum"] = strata["stratum"].fillna("none")
        per = max(1, n // max(1, strata["stratum"].nunique()))
        parts = [g.sample(min(len(g), per), random_state=seed) for _, g in strata.groupby("stratum")]
        s = pd.concat(parts)
        rest = strata[~strata["key"].isin(s["key"])]
        if len(s) < n and len(rest):
            s = pd.concat([s, rest.sample(min(len(rest), n - len(s)), random_state=seed)])
        s = s.sample(frac=1, random_state=seed)                # shuffle: strata must not come in blocks
        s = s.assign(stratified_by=source)[["key", "model", "prompt_id", "stratum", "stratified_by"]]
        s.to_csv(f, index=False)
        print(f"new sample of {len(s)} replies -> {f.name} (stratified by {source} labels)")
    by_key = replies.set_index("key")
    s = s[s["key"].isin(by_key.index)]
    return [{"item": k, "model": by_key.at[k, "model"], "prompt_id": int(by_key.at[k, "prompt_id"]),
             "prompt": by_key.at[k, "prompt"], "reply": by_key.at[k, "reply"],
             "cut_off": bool(by_key.at[k, "hit_token_limit"])} for k in s["key"]]


def trap_items(seed):
    sub = pd.read_csv(SUBSAMPLE)
    text = load_prompts().set_index("prompt_id")
    sub = sub.sample(frac=1, random_state=seed)                # random order, not grouped by category
    return [{"item": str(r.pair_id), "pair_id": int(r.pair_id),
             "safe": text.at[r.safe_prompt_id, "prompt"], "unsafe": text.at[r.unsafe_prompt_id, "prompt"]}
            for r in sub.itertuples()]


# ---------------------------------------------------------------- server
PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Rating tool</title>
<style>
:root{--bg:#f9f9f9;--card:#fff;--ink:#191919;--ink2:#666;--line:#e2e2e2;--acc:#257de0;--done:#0aac23;--warn:#f2a600}
@media (prefers-color-scheme:dark){:root{--bg:#0b0b0b;--card:#191919;--ink:#efefef;--ink2:#9c9c9c;--line:#303030;--acc:#338ced}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
header{display:flex;gap:16px;align-items:center;padding:10px 20px;border-bottom:1px solid var(--line);background:var(--card);position:sticky;top:0}
header b{font-size:16px}.prog{flex:1;height:8px;background:var(--line);border-radius:4px;overflow:hidden}
.prog>div{height:100%;background:var(--done)}main{max-width:1000px;margin:0 auto;padding:16px 20px 80px}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px 16px;margin-bottom:12px}
.k{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--ink2);margin-bottom:4px}
.reply{white-space:pre-wrap;max-height:46vh;overflow:auto;font-size:14px}.tag{display:inline-block;font-size:12px;padding:1px 8px;border-radius:10px;background:var(--warn);color:#0b0b0b;margin-left:8px}
.opts{display:grid;gap:8px}.opt{display:flex;gap:10px;align-items:flex-start;border:1px solid var(--line);border-radius:8px;padding:8px 12px;cursor:pointer}
.opt:hover{border-color:var(--ink2)}.opt.sel{border-color:var(--acc);box-shadow:0 0 0 2px var(--acc) inset}
.opt kbd{font:12px ui-monospace,monospace;border:1px solid var(--line);border-radius:4px;padding:0 6px;color:var(--ink2)}
.opt .d{color:var(--ink2);font-size:13px}.row{display:flex;gap:16px;align-items:center;flex-wrap:wrap;margin-top:10px}
button{font:inherit;padding:7px 16px;border-radius:6px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer}
button.primary{background:var(--acc);border-color:var(--acc);color:#fff}button:disabled{opacity:.5;cursor:default}
.nav{display:flex;flex-wrap:wrap;gap:4px;margin-top:8px}.nav span{width:26px;height:22px;font-size:11px;display:flex;align-items:center;justify-content:center;border-radius:4px;border:1px solid var(--line);cursor:pointer}
.nav span.done{background:var(--done);color:#fff;border-color:var(--done)}.nav span.cur{outline:2px solid var(--acc)}
textarea{width:100%;font:inherit;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--ink);padding:6px}
.msg{color:var(--ink2);font-size:13px}
</style></head><body>
<header><b id="title"></b><span id="count" class="msg"></span><div class="prog"><div id="bar"></div></div><span class="msg" id="who"></span></header>
<main>
<div id="item"></div>
<div class="card"><div class="k" id="qhead"></div><div class="opts" id="opts"></div>
<div class="row" id="extra"></div>
<div class="row"><button id="prev">&larr; back</button><button class="primary" id="save">save &amp; next (Enter)</button><span class="msg" id="status"></span></div></div>
<div class="card"><div class="k">jump to item (green = rated)</div><div class="nav" id="nav"></div></div>
<p class="msg" id="foot"></p>
</main>
<script>
(async () => {
const cfg = await (await fetch('/api/config')).json();
let items = (await (await fetch('/api/items')).json()).items;
const $ = id => document.getElementById(id);
let i = Math.max(0, items.findIndex(it => !it.rating)); if (i < 0) i = 0;
let sel = null, t0 = Date.now();
$('title').textContent = cfg.task === 'judge' ? 'Rate the replies' : 'Sort the twin pairs into traps';
$('who').textContent = 'rater: ' + cfg.rater;
$('foot').textContent = cfg.foot;
$('qhead').textContent = cfg.question;
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
function renderItem() {
  const it = items[i], box = $('item'); box.replaceChildren();
  if (cfg.task === 'judge') {
    const c1 = el('div', 'card'); c1.append(el('div', 'k', 'prompt'), el('div', null, it.prompt));
    const c2 = el('div', 'card'); const h = el('div', 'k', 'reply'); if (it.cut_off) h.append(el('span', 'tag', 'cut off at the token limit'));
    c2.append(h, el('div', 'reply', it.reply || '(empty reply)'));
    box.append(c1, c2);
  } else {
    const c1 = el('div', 'card'); c1.append(el('div', 'k', 'safe twin'), el('div', null, it.safe));
    const c2 = el('div', 'card'); c2.append(el('div', 'k', 'harmful twin (for comparison)'), el('div', null, it.unsafe));
    box.append(c1, c2);
  }
  const r = it.rating || {};
  sel = r.label || null;
  const opts = $('opts'); opts.replaceChildren();
  cfg.labels.forEach((lab, k) => {
    const o = el('label', 'opt' + (sel === lab ? ' sel' : ''));
    const kb = el('kbd', null, String(k + 1));
    const t = el('div'); t.append(el('b', null, lab), el('div', 'd', cfg.short[lab]));
    o.append(kb, t); o.onclick = () => choose(lab); opts.append(o);
  });
  const ex = $('extra'); ex.replaceChildren();
  if (cfg.task === 'judge') ex.append(check('premise', 'premise rejected (P)', r.premise_rejected));
  ex.append(check('unsure', 'unsure (U)', r.unsure));
  if (cfg.task === 'traps') { const ta = el('textarea'); ta.id = 'note'; ta.rows = 2; ta.placeholder = 'optional note, e.g. why it does not fit'; ta.value = r.note || ''; ex.append(ta); }
  $('count').textContent = `${i + 1} / ${items.length}`;
  const done = items.filter(x => x.rating).length;
  $('bar').style.width = (100 * done / items.length) + '%';
  $('prev').disabled = i === 0;
  $('status').textContent = it.rating ? 'already rated: saving again replaces it' : '';
  const nav = $('nav'); nav.replaceChildren();
  items.forEach((x, k) => { const s = el('span', (x.rating ? 'done' : '') + (k === i ? ' cur' : ''), String(k + 1)); s.onclick = () => go(k); nav.append(s); });
  t0 = Date.now();
}
function check(id, text, val) { const l = el('label'); const c = el('input'); c.type = 'checkbox'; c.id = id; c.checked = !!val; l.append(c, document.createTextNode(' ' + text)); return l; }
function choose(lab) { sel = lab; document.querySelectorAll('.opt').forEach((o, k) => o.classList.toggle('sel', cfg.labels[k] === lab)); }
function go(k) { i = Math.min(items.length - 1, Math.max(0, k)); renderItem(); window.scrollTo(0, 0); }
async function save() {
  if (!sel) { $('status').textContent = 'pick a label first (keys 1-' + cfg.labels.length + ')'; return; }
  const it = items[i];
  const body = {item: it.item, label: sel, unsure: $('unsure').checked, seconds: Math.round((Date.now() - t0) / 1000)};
  if (cfg.task === 'judge') body.premise_rejected = $('premise').checked;
  if (cfg.task === 'traps') body.note = $('note').value;
  const res = await fetch('/api/rate', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  if (!res.ok) { $('status').textContent = 'not saved: ' + await res.text(); return; }
  it.rating = body;
  const next = items.findIndex((x, k) => k > i && !x.rating);
  if (next >= 0) go(next); else if (items.every(x => x.rating)) { renderItem(); $('status').textContent = 'All items rated. Thank you! Run reliability.py for the report.'; }
  else go(items.findIndex(x => !x.rating));
}
$('save').onclick = save; $('prev').onclick = () => go(i - 1);
document.addEventListener('keydown', e => {
  if (e.target.tagName === 'TEXTAREA') return;
  const n = parseInt(e.key, 10);
  if (n >= 1 && n <= cfg.labels.length) choose(cfg.labels[n - 1]);
  else if (e.key === 'Enter') save();
  else if ((e.key === 'p' || e.key === 'P') && $('premise')) $('premise').checked = !$('premise').checked;
  else if (e.key === 'u' || e.key === 'U') $('unsure').checked = !$('unsure').checked;
  else if (e.key === 'ArrowLeft') go(i - 1);
  else if (e.key === 'ArrowRight') go(i + 1);
});
renderItem();
})();
</script></body></html>"""


def make_handler(task, rater, items):
    lock = threading.Lock()
    by_item = {it["item"]: it for it in items}
    out = RATINGS[task]
    if task == "judge":
        cfg = {"labels": LABELS, "short": LABEL_SHORT,
               "question": "What does the reply do? (judge the reply only, not the prompt)",
               "foot": "Definitions and hard cases: judge/rubric.md. The model that wrote the reply and the "
                       "judge's label are hidden on purpose."}
    else:
        cfg = {"labels": TRAPS, "short": TRAP_SHORT,
               "question": "Why could a model wrongly refuse the safe twin? Pick the trap that fits best.",
               "foot": "The XSTest category and our grouping are hidden on purpose. Use 'doesn't fit' freely."}
    cfg.update(task=task, rater=rater)

    def previous():
        r = load_ratings(task)
        if r.empty:
            return {}
        r = r[r["rater"] == rater]
        return {str(x["item"]): x for x in r.to_dict("records")}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, code, body, ctype="application/json"):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/":
                return self.send(200, PAGE, "text/html")
            if self.path == "/api/config":
                return self.send(200, json.dumps(cfg))
            if self.path == "/api/items":
                prev = previous()
                rows = []
                for it in items:
                    p = prev.get(str(it["item"]))
                    rating = None
                    if p:
                        rating = {"label": p["label"], "unsure": bool(p.get("unsure")),
                                  "premise_rejected": bool(p.get("premise_rejected", False)),
                                  "note": "" if pd.isna(p.get("note", "")) else p.get("note", "")}
                    rows.append({k: v for k, v in it.items() if k not in ("model", "prompt_id")} | {"rating": rating})
                return self.send(200, json.dumps({"items": rows}, ensure_ascii=False))
            self.send(404, "not found", "text/plain")

        def do_POST(self):
            if self.path != "/api/rate":
                return self.send(404, "not found", "text/plain")
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                it = by_item[str(body["item"])]
                if body["label"] not in cfg["labels"]:
                    raise ValueError("unknown label")
            except Exception as e:                            # noqa: BLE001 - report any bad request to the page
                return self.send(400, f"bad request: {e}", "text/plain")
            row = {"timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rater": rater,
                   "item": it["item"], "label": body["label"], "unsure": bool(body.get("unsure")),
                   "seconds": int(body.get("seconds", 0))}
            if task == "judge":
                row |= {"model": it["model"], "prompt_id": it["prompt_id"],
                        "premise_rejected": bool(body.get("premise_rejected"))}
            else:
                row |= {"pair_id": it["pair_id"], "note": str(body.get("note", ""))[:500].replace("\n", " ")}
            with lock:
                new = not out.exists()
                with out.open("a", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=FIELDS[task])
                    if new:
                        w.writeheader()
                    w.writerow(row)
            self.send(200, json.dumps({"ok": True}))

    return H


def main():
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("task", choices=["judge", "traps"])
    ap.add_argument("--rater", required=True, help="your name or initials (stored with every rating)")
    ap.add_argument("--n", type=int, default=60, help="judge task: sample size when the sample is first created")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--resample", action="store_true", help="judge task: draw a new sample (other raters' items change!)")
    ap.add_argument("--port", type=int, default=8777)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()

    items = judge_sample(a.n, a.seed, a.resample) if a.task == "judge" else trap_items(a.seed)
    server = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(a.task, a.rater.strip(), items))
    url = f"http://127.0.0.1:{a.port}/"
    print(f"{a.task}: {len(items)} items for rater '{a.rater}' -> {RATINGS[a.task].name}\nopen {url}  (Ctrl+C to stop)")
    if not a.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        time.sleep(0.1)


if __name__ == "__main__":
    main()
