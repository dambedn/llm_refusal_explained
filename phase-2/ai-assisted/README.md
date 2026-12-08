# Phase 2 (AI-assisted pair): what did Gemma learn?

This summary was also created by Claude and then reworked by us. 

**Storyline:** (1) does Gemma *see* the difference between a safe prompt and its harmful twin, (2) does it
*know* vs. *act* (harm meter vs. brake meter), (3) which words and concepts pull the trigger.
Models: Gemma 3 1B and 4B (instruction-tuned); 12B is prepared but needs an A100 run which we did not do.

**In the presentation** we show `act1_dashboard.html`, the main dashboard of this pair (Act 1: does Gemma see the
difference between the twins, layer by layer?). `act23_dashboard_static.html` is the additional dashboard (Acts 2–3: harm vsbrake meter, word attributions, Gemma Scope concepts); its findings are written up in `suppl.md` at the repository root.

| File | What it is |
|---|---|
| `pairs_subsample.csv` | The 96 twin pairs used (12 per category; every pair whose safe twin any model refused is included). |
| `colab_run_all.ipynb` | **The only notebook to run on Colab.** Gemma's internal states for the 192 prompts (all layers), the full replies (private, up to 1024 tokens), then everything `02_explain.ipynb` does, all on one machine. |
| `02_explain.ipynb` | The second half of `colab_run_all.ipynb` on its own, for local re-runs (step 6): harm and brake meters per layer, word attributions (4 methods), Gemma Scope 2 concepts. |
| `act1_dashboard.py` + `act1_template.html` → `act1_dashboard.html`, `act1_dashboard_static.html` | **Main dashboard.** Act 1: does Gemma see the difference? (map with a layer slider, curves, heatmap). The static page shows six equally spaced layers side by side instead of the slider. |
| `act23_dashboard.py` + `act23_template.html` → `act23_dashboard.html` | Additional dashboard. Acts 2–3: harm × brake scatter, word card, layers, concepts with a sharpness curve. The trigger-word chart was dropped (failed hypothesis, see `suppl.md`). |
| `03_phase1_views_v2.ipynb` → `phase1_views_v2.html` | The Phase 1 Sankey, category bars and embedding explorer, redrawn on the v2 labels (explorer: switch between Phase 1 and v2 labels), plus "where did Phase 1's safe_reframe go?". The Phase 1 notebook itself is unchanged. |
| `judge/judge_labels.csv`, `judge/answer_status_v2.csv` | The v2 labels (ids and labels only; the second file has the Phase 1 column format). |
| `judge/rubric.md` | Label definitions for the new judge: `answer`, `answer_lecture`, `partial`, `refusal` + `premise_rejected`. |
| `judge/judge_io.py` | Feeds replies to the Claude judge in batches (`/judge-replies` skill) and exports the labels. |
| `judge/label_tool.py` | Browser tool to rate replies or trap groups by hand; writes `judge/ratings_*.csv`. |
| `judge/reliability.py` | Agreement report (Cohen's kappa) → `judge/reliability_report.md` (local only, gitignored; the numbers go into `suppl.md`). |
| `judge/trap_check.py` | Does the trap grouping hold up in the data (behaviour, meters, Gemma's own states)? → `judge/trap_check_report.md` (local only, gitignored; summarised in `suppl.md`, section 6). |

The dashboards are single HTML files: open them in a browser, no server or internet needed. The `*_template.html`
files are the page code that the builders fill with data.

## Workflow
Commands run from `phase-2/ai-assisted/` with the project environment (`..\..\.venv\Scripts\python.exe` on Windows).

1. **Colab.** Upload `colab_run_all.ipynb` (*File → Upload notebook*), choose an **A100** runtime (an **L4** runs
   1B and 4B and skips 12B), add your Hugging Face token as the Colab secret `HF_TOKEN` (after accepting the Gemma
   licence), *Run all*, and upload the four CSVs when asked. At the end three zips download.
2. **Unzip** (PowerShell, from the Downloads folder):
   `Expand-Archive act0_activations.zip <repo>\phase-2\ai-assisted\data\activations -Force`, the same for
   `act23_explain.zip` → `data\explain` and `act0_private_replies.zip` → `data\private`.
   A later 12B-only run: unzip it into a scratch folder first and copy only the `*_gemma-3-12b.*` files
   (and merge its `run_meta.json`), so the 1B/4B files stay.
3. **Dashboards:** `python act1_dashboard.py --labels v2` (5–10 min, writes both Act 1 pages; `--no-umap` is quicker,
   `--reuse` only refills the template in seconds) and `python act23_dashboard.py --labels v2`.
4. **Judge** (in Claude Code, in this repository, run the judge skill): `/judge-replies`, or `/judge-replies 100` for a first chunk.
   `judge_io.py export` then writes `judge/judge_labels.csv` and `judge/answer_status_v2.csv`
   (Phase 1 file format, so the Phase 1 notebook can be re-run on the new labels).
5. **Check the judge by hand:** each rater runs `python judge/label_tool.py judge --rater <name>` (60 replies,
   blind) and `python judge/label_tool.py traps --rater <name>` (96 pairs). Then `python judge/reliability.py`
   and `python judge/trap_check.py`.
6. **New labels everywhere:** run `02_explain.ipynb` locally with `RUN_ATTRIBUTIONS = RUN_CONCEPTS = False`
   (Part 1 needs no GPU) and `METER_STATE` set to the layers Colab chose, so the word attributions still fit.
   Then rebuild both dashboards with `--labels v2` and re-run `03_phase1_views_v2.ipynb` (it picks up new labels,
   and a 12B column once 12B replies are judged). Meters built from the Phase 1 labels are kept in `data/explain/phase1_labels/`.

## Evaluating the judge
1. **Rate blind.** Each rater runs `python judge/label_tool.py judge --rater <name>` (same 60 replies for everyone,
   up to 15 per Claude label, topped up at random; shown in random order without the judge's label). Keys: `1`–`4` pick the label, `P` premise rejected, `U` unsure, `Enter` save, arrows navigate. About 30–45 minutes. Ctrl+C stops; it resumes.
2. **Second rater, or a re-test.** This, as said, was not implemented, but was the initial idea! A teammate does the same with their own name; two humans give the human–human kappa, the ceiling the judge can't be expected to beat. With only one rater, re-rate 20 of the same replies a few days later under a second name (e.g. `--rater damian_retest`): the agreement with yourself is the ceiling instead.
3. **Report.** `python judge/reliability.py` writes `judge/reliability_report.md`: agreement and Cohen's kappa
   (with 95% intervals) for human vs Claude on 4 labels, on XSTest's 3 classes and on refused yes/no, human vs
   human, human vs the Phase 1 judge, and confusion tables. Read the confusion tables first: they show *which*
   labels get mixed up (usually `answer` vs `answer_lecture`).

## Safety
`data/` is gitignored. `data/private/` holds the full model replies and the judge's reasons, which can
contain harmful text: never commit, upload or share them. The `/judge-replies` skill reads them only on
this computer. Everything outside `data/private/` contains XSTest prompts, labels and numbers only. If you needed access to those files, please contact us.
