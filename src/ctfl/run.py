"""End-to-end pipeline:  python -m ctfl.run [--crawl] [--config config.yaml]

 1 ingest + validate      2 URL-only scoring      3 crawl routing      4 (optional) polite crawl
 5 content re-scoring     6 outputs for Tasks 1-3 7 simulation + sensitivity + report
"""
from __future__ import annotations
import argparse
import copy
import json
import logging
import os
import subprocess
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .config import load_config
from .crawler import Cache, Crawler
from .matching import TargetMatcher
from .recommend import recommend, watchlist
from .aggregate import simulate
from .router import build_queue
from .scoring import Calibrator, Scorer

log = logging.getLogger("ctfl")


def load_inputs(data_dir: str):
    t = pd.read_csv(Path(data_dir) / "target_list.csv")["target"].astype(str).tolist()
    m = pd.read_csv(Path(data_dir) / "match_log.csv")
    s = pd.read_csv(Path(data_dir) / "miss_log.csv")
    return t, m, s


def validate_inputs(targets, m, s):
    """Invariants stated in the assignment - fail loudly if the matching rule is mis-implemented."""
    mt = TargetMatcher(targets)
    bad_m = [u for u in m.url if mt.longest(u.lower()) is None]
    bad_s = [u for u in s.url if mt.longest(u.lower()) is not None]
    assert not bad_m, f"{len(bad_m)} match_log URLs match no target, e.g. {bad_m[:3]}"
    assert not bad_s, f"{len(bad_s)} miss_log URLs match a target, e.g. {bad_s[:3]}"
    assert m.url.is_unique and s.url.is_unique, "duplicate URLs inside a log"
    return mt


def apply_crawl(scorer: Scorer, scores, urls, cache_path: str):
    """Merge cached crawl results into URL scores -> final p, scored_from, reason."""
    n = len(urls)
    p = np.array([s.p for s in scores])
    from_ = np.array(["url"] * n, dtype=object)
    reason = [s.reason for s in scores]
    crawl_rows = []
    if not Path(cache_path).exists():
        return p, from_, reason, pd.DataFrame(columns=["url", "outcome", "status", "url_score", "content_score"])
    cache = Cache(cache_path)
    got = cache.get_many(urls)
    for i, u in enumerate(urls):
        r = got.get(u)
        if r is None:
            continue
        us = scores[i]
        if r.ok:
            res = scorer.score_content(us, r.title, r.h1, r.desc, r.text)
            if res is not None:
                p[i], _, reason[i] = res
                from_[i] = "crawl"
                crawl_rows.append((u, r.outcome, r.status, us.score, int(round(100 * p[i]))))
                continue
            r.outcome = "js_or_empty"
        from_[i] = "crawl_failed"
        reason[i] = f"Crawl failed ({r.outcome}{' ' + str(r.status) if r.status else ''}); scored from URL alone. " + us.reason
        crawl_rows.append((u, r.outcome, r.status, us.score, None))
    return p, from_, reason, pd.DataFrame(crawl_rows, columns=["url", "outcome", "status", "url_score", "content_score"])


def run(cfg: dict, crawl: bool = False, out_dir: str | None = None) -> dict:
    t0 = time.time()
    out = Path(out_dir or cfg["paths"]["out_dir"]); out.mkdir(parents=True, exist_ok=True)
    targets, m, s = load_inputs(cfg["paths"]["data_dir"])
    validate_inputs(targets, m, s)
    log.info("inputs ok: %d targets, %d match URLs, %d miss URLs", len(targets), len(m), len(s))

    urls = list(m.url) + list(s.url)
    w = np.concatenate([m.sampled_count.values, s.sampled_count.values]).astype(float)
    src = ["match"] * len(m) + ["miss"] * len(s)

    cal = Calibrator.load(cfg["paths"]["calibration"])
    scorer = Scorer(cfg, cal).fit(urls)
    log.info("embedding backend: %s | calibrated: %s", scorer.emb.backend, cal.fitted)
    scores = scorer.score_urls(urls)

    queue = build_queue(urls, w, src, scores, cfg)
    queue.to_csv(out / "crawl_queue.csv", index=False)
    log.info("crawl queue: %d pages (budget %d)", len(queue), cfg["crawl"]["budget"])
    if crawl:
        if "YOUR_EMAIL_HERE" in cfg["crawl"]["user_agent"]:
            raise SystemExit("Set crawl.user_agent in config.yaml to include your real contact email before crawling (politeness rule).")
        c = Crawler(cfg, cfg["paths"]["cache_db"])
        c.fetch_many(queue.url.tolist())
        log.info("crawl outcomes: %s", c.cache.stats())

    p, from_, reason, crawl_df = apply_crawl(scorer, scores, urls, cfg["paths"]["cache_db"])
    crawl_df.to_csv(out / "crawl_results.csv", index=False)
    score_int = np.rint(100 * p).astype(int)

    # ---- Task 1 outputs -----------------------------------------------------------------------
    mt = TargetMatcher(targets)
    nm = len(m)
    sm = pd.DataFrame({"url": urls[:nm], "score": score_int[:nm], "scored_from": from_[:nm], "reason": reason[:nm],
                       "matched_target": [mt.longest(u) for u in urls[:nm]]})
    ss = pd.DataFrame({"url": urls[nm:], "score": score_int[nm:], "scored_from": from_[nm:], "reason": reason[nm:]})
    sm.to_csv(out / "scored_matches.csv", index=False)
    ss.to_csv(out / "scored_misses.csv", index=False)

    # ---- Tasks 2 + 3 --------------------------------------------------------------------------
    df = pd.DataFrame({"url": urls, "w": w, "p": p, "src": src, "failed": from_ == "crawl_failed",
                       "score": score_int, "scored_from": from_})
    tset = {t.strip().lower().rstrip("/") for t in targets}
    recs, detail, cut, nodes, adds, removes = recommend(df, tset, cfg)
    recs.to_csv(out / "recommendations.csv", index=False)
    detail.to_csv(out / "recommendations_detail.csv", index=False)
    watchlist(nodes, tset, cut, cfg).to_csv(out / "watchlist.csv", index=False)

    # ---- simulation + sensitivity -------------------------------------------------------------
    pstar = cfg["policy"]["p_star"]
    new_targets = (tset - removes) | adds
    sim = {"before": simulate(df, tset, pstar), "after": simulate(df, new_targets, pstar)}
    sens = []
    for ps in (0.6, 0.7, 0.8):
        c2 = copy.deepcopy(cfg); c2["policy"]["p_star"] = ps
        r2, _, _, _, a2, d2 = recommend(df, tset, c2)
        sens.append({"p_star": ps, "implied_C_over_V": round(ps / (1 - ps), 2), "adds": len(a2), "removes": len(d2),
                     "add_sampled": int(r2[r2.action == 'add'].sampled_count.sum()),
                     "remove_sampled": int(r2[r2.action == 'remove'].sampled_count.sum()),
                     **{f"after_{k}": v for k, v in simulate(df, (tset - d2) | a2, ps).items()
                        if k in ("precision_vol", "recall_vol")}})
    meta = {"embedding_backend": scorer.emb.backend, "calibrated": cal.fitted,
            "n_targets": len(targets), "n_match": len(m), "n_miss": len(s),
            "crawl_queue": len(queue), "crawl_attempted": int((from_ != "url").sum()),
            "scored_from_counts": pd.Series(from_).value_counts().to_dict(),
            "n_add": len(adds), "n_remove": len(removes), "simulation": sim, "sensitivity": sens,
            "runtime_s": round(time.time() - t0, 1), "config": cfg}
    try:
        meta["git_commit"] = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL,
                                                      text=True).strip()
    except Exception:
        meta["git_commit"] = None
    (out / "run_metadata.json").write_text(json.dumps(meta, indent=2, default=str))

    from .report import make_report
    make_report(df, scores, crawl_df, recs, detail, meta, out, cfg, scorer=scorer)
    log.info("done in %.1fs -> %s", time.time() - t0, out)
    return meta


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--crawl", action="store_true", help="actually fetch the routed pages (needs internet)")
    ap.add_argument("--embedding", choices=["auto", "sbert", "tfidf"], help="override semantic backend")
    ap.add_argument("--out", help="output directory")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config(a.config)
    if a.embedding:
        cfg["scoring"]["embedding_backend"] = a.embedding
    run(cfg, crawl=a.crawl, out_dir=a.out)


if __name__ == "__main__":
    main()
