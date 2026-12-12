# Contextual Targeting Feedback Loop (AtomicAds AI/ML take-home)

Reads the **match log**, **miss log** and **target list**, scores every URL against the campaign brief
(URL-first, crawling only where the URL is not enough), audits what we bid on (precision), mines what we
missed (recall) and outputs `recommendations.csv` (what to add / remove, at the right level).

> **Data confidentiality:** the assignment says not to share the data files or brief outside the assignment.
> Create this GitHub repo as **private** and share it with the hiring team (or delete `data/` before pushing
> to a public repo - the code only needs the three CSVs in `data/`).

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && pip install -e .
# optional but recommended: real semantic model (auto-detected, otherwise TF-IDF fallback is used)
pip install sentence-transformers

make test            # 38 tests (matching rule, parser, stats, tree-cut, crawler vs. a local server, invariants)
make run             # ~10 s: score -> route -> recommend -> outputs/  (uses crawl cache if present)
```
Crawling (needs internet; **first put your real email in `crawl.user_agent` in `config.yaml`**):
```bash
make crawl           # fetches the routed pages politely, caches them in cache/crawl.sqlite, then re-runs everything
make run             # re-run any time: cached pages are never fetched twice
```
Ground-truth workflow (this is what makes the sanity checks honest):
```bash
make gold-sample     # -> gold/gold_to_label.csv   (200 URLs, stratified, shows NO model score)
#  open each page, fill label=1 (relevant) / 0 (not), save as gold/gold_labels.csv
make gold-eval       # precision / recall / F0.5 / AUC / reliability on the held-out half
make gold-fit        # (optional) fit Platt calibration on the calibration half -> make run applies it
```

## Outputs (`outputs/`)
| file | what |
|---|---|
| `scored_matches.csv`, `scored_misses.csv`, `recommendations.csv` | the three required deliverables (exact columns from the brief) |
| `recommendations_detail.csv` | extra columns: Wilson interval, relevant share, waste, retained volume |
| `watchlist.csv` | irrelevant sub-sections inside entries we *keep* (e.g. `realtor.com/international`) |
| `crawl_queue.csv`, `crawl_results.csv` | which pages the router chose and why; crawl outcomes incl. failures |
| `report/summary.md`, `report/*.png` | distributions, KS, URL-vs-content agreement, trap set, gold metrics, simulation, sensitivity |
| `run_metadata.json` | config, semantic backend used, counts, git commit |

## How it works (one paragraph per stage; code in `src/ctfl/`)
1. **`matching.py`** - the assignment's matching rule, exactly (entry = whole URL or prefix ending at `/`). Inputs are validated against it.
2. **`urlparse.py`** - splits on `/ - _ .`, segments glued words (`realestateandhomes`), classifies IDs/dates/hashes/extensions, keeps **domain words and path words in separate zones**, extracts US-state evidence (`city_st`), builds a URL *template*, counts informative words.
3. **`lexicon.py` + `scoring.py`** - two independent views fused in logit space:
   `logit = (w_lex*L_lex + w_emb*L_emb)/(w_lex+w_emb) + G_geo`, `score = round(100*sigmoid(logit))`.
   *Lexical*: `L = prior + P - N`, where positive/negative evidence uses diminishing returns (`sum gamma^j * w_(j)`, gamma=0.6) and negatives are amplified x1.3 ("recipes, even on home sites"). *Semantic*: cosine to positive vs negative topic prototypes (SBERT, or TF-IDF fallback). *Geography* is evidence, hard only on strong signals. Fusion weights are hand-set; **nothing is fitted on pseudo-labels**.
4. **`router.py`** - crawl only when `H(p) > 0.8 bits`, or `<2 informative words and H(p) > 0.5`, or the two views disagree by `> 0.35`; plus an **audit sample** of every high-traffic URL template; ranked by value of information, capped per template and by budget.
5. **`crawler.py`** - robots.txt (RFC 9309), <=1 req/s/domain, descriptive UA, SQLite cache of *every* response, failures classified not dropped, `trafilatura` boilerplate removal.
6. **`aggregate.py` / `recommend.py`** - both logs go into one path trie; a DP picks the utility-maximising set of entries (a "cut"); recommendations = diff(cut, current list). New entries must also pass Wilson-bound gates; existing entries are judged with a more lenient threshold (hysteresis). See the docstring for the maths.

## Key assumptions (all in `config.yaml`)
* `p_star = 0.70` => implied cost/value ratio C/V = 2.33 (a **business assumption**, not from the brief); `review_floor = 0.40`. Sensitivity at 0.6/0.7/0.8 is in the report.
* Logs are top-URL samples (they cover ~10% of matched and ~1.4% of missed traffic) -> `unseen_uplift = 0.25` and Wilson gates.
* A failed crawl keeps the URL score, is flagged `crawl_failed`, and can never support an *add*.

## Before you submit (checklist)
- [ ] `crawl.user_agent` has your real email -> `make crawl` -> `make run`
- [ ] Label `gold/gold_to_label.csv` -> save `gold/gold_labels.csv` -> `make gold-eval` (optionally `make gold-fit && make run`)
- [ ] `pip install sentence-transformers` then `make run` (outputs/run_metadata.json should say backend `sbert`)
- [ ] Copy the real numbers from `outputs/report/summary.md` into the `[FILL]` slots of `WRITEUP.md`
- [ ] `make test` is green; repo is **private** and shared with the hiring team
