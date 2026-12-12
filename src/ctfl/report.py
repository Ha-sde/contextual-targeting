"""Sanity-check report (Task 1 evidence): distributions, KS, bands, agreement, trap set, simulation, gold set."""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def band(score, rel=70, rev=40):
    return np.where(score >= rel, "relevant", np.where(score >= rev, "review", "not_relevant"))


def trap_results(scorer, path="tests/trap_urls.csv", rel=70, rev=40):
    if not Path(path).exists():
        return None
    t = pd.read_csv(path)
    sc = scorer.score_urls(t.url.tolist())
    t["score"] = [s.score for s in sc]
    exp = {"relevant": lambda s: s >= rel, "not": lambda s: s < rev, "review": lambda s: rev <= s < rel}
    t["pass"] = [exp[e](s) for e, s in zip(t.expected, t.score)]
    t["reason"] = [s.reason for s in sc]
    return t


def make_report(df, scores, crawl_df, recs, detail, meta, out: Path, cfg: dict, scorer=None):
    rel = round(100 * cfg["policy"]["p_star"]); rev = round(100 * cfg["policy"]["review_floor"])
    rpt = out / "report"; rpt.mkdir(exist_ok=True)
    m, s = df[df.src == "match"], df[df.src == "miss"]
    L = ["# Run summary (auto-generated)\n"]
    L.append(f"- semantic backend: **{meta['embedding_backend']}**; calibrated: {meta['calibrated']}; "
             f"scored_from: {meta['scored_from_counts']}\n")

    # distributions + KS
    rows = []
    for nm, g in (("match_log", m), ("miss_log", s)):
        b = pd.Series(band(g.score.values, rel, rev))
        w = g.w.values
        rows.append({"log": nm, "urls": len(g), "mean_score": round(g.score.mean(), 1), "median": g.score.median(),
                     f"%relevant(>={rel})": round(100 * (b == 'relevant').mean(), 1),
                     f"%review({rev}-{rel-1})": round(100 * (b == 'review').mean(), 1),
                     f"%not(<{rev})": round(100 * (b == 'not_relevant').mean(), 1),
                     "%relevant by traffic": round(100 * w[(b == 'relevant').values].sum() / w.sum(), 1)})
    ks = stats.ks_2samp(m.score, s.score)
    L.append("## Score distributions\n\n" + pd.DataFrame(rows).to_markdown(index=False) +
             f"\n\nKS statistic match vs miss = **{ks.statistic:.3f}** (p={ks.pvalue:.1e}). "
             "The match log skews high but is NOT clean - that is exactly what Task 2 audits.\n")
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.4))
    for a, (nm, g) in zip(ax, (("match_log", m), ("miss_log", s))):
        a.hist(g.score, bins=20, weights=g.w, color="#2a7" if nm == "match_log" else "#c55")
        a.axvline(rel, ls="--", c="k"); a.axvline(rev, ls=":", c="k")
        a.set_title(f"{nm} (traffic-weighted)"); a.set_xlabel("score")
    fig.tight_layout(); fig.savefig(rpt / "score_distributions.png", dpi=130); plt.close(fig)

    # agreement url vs content
    if crawl_df is not None and len(crawl_df) and crawl_df.content_score.notna().any():
        c = crawl_df.dropna(subset=["content_score"])
        rho = stats.spearmanr(c.url_score, c.content_score).correlation if len(c) > 2 else float("nan")
        c = c.assign(gap=(c.content_score - c.url_score).abs()).sort_values("gap", ascending=False)
        L.append(f"## URL-only vs content score (crawled pages)\n\n{len(c)} pages; Spearman rho = {rho:.2f}. "
                 f"Largest gaps (inspect and explain these in the write-up):\n\n" + c.head(12).to_markdown(index=False) + "\n")
        fig, a = plt.subplots(figsize=(4.2, 4)); a.scatter(c.url_score, c.content_score, s=8)
        a.plot([0, 100], [0, 100], "k--"); a.set_xlabel("URL-only score"); a.set_ylabel("content score")
        fig.tight_layout(); fig.savefig(rpt / "url_vs_content.png", dpi=130); plt.close(fig)
        L.append("Crawl outcomes: " + str(crawl_df.outcome.value_counts().to_dict()) + "\n")
    else:
        L.append("## URL-only vs content score\n\n_No crawled pages in the cache yet - run `make crawl` then `make run`._\n")

    # trap set
    if scorer is not None:
        t = trap_results(scorer, rel=rel, rev=rev)
        if t is not None:
            L.append(f"## Keyword-trap regression set\n\n{int(t['pass'].sum())}/{len(t)} pass "
                     "(written by hand during development - a regression suite, NOT an unbiased estimate).\n\n"
                     + t[["url", "expected", "score", "pass"]].to_markdown(index=False) + "\n")
            t.to_csv(rpt / "trap_results.csv", index=False)

    # gold
    from .gold import evaluate_gold
    g = evaluate_gold(df, cfg, write_calibration=False)
    L.append("## Gold set (hand-labelled)\n\n" + (g if isinstance(g, str) else "_not available_") + "\n")

    # recommendations
    sim = meta["simulation"]
    L.append("## Recommendations\n\n"
             f"{(recs.action=='add').sum()} adds ({recs[recs.action=='add'].level.value_counts().to_dict()}), "
             f"{(recs.action=='remove').sum()} removals ({recs[recs.action=='remove'].level.value_counts().to_dict()}).\n\n"
             "Score-based what-if on the observed universe (in-sample; not ground truth):\n\n" +
             pd.DataFrame(sim).T.round(3).to_markdown() + "\n\n### Sensitivity to the business assumption p* (C/V)\n\n" +
             pd.DataFrame(meta["sensitivity"]).to_markdown(index=False) + "\n\n### Top removals\n\n" +
             recs[recs.action == "remove"].head(10)[["target", "level", "score", "url_count", "sampled_count"]].to_markdown(index=False) +
             "\n\n### Top additions\n\n" +
             recs[recs.action == "add"].head(15)[["target", "level", "score", "url_count", "sampled_count"]].to_markdown(index=False) + "\n")
    (rpt / "summary.md").write_text("\n".join(L))
