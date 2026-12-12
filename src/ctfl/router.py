"""Crawl routing: decide WHICH pages are worth fetching.

A page is a crawl candidate when the URL alone is not enough:
  ambiguous : H(p) > entropy_trigger bits        (score near the decision boundary; p in ~[0.24, 0.76])
  low_info  : <2 informative words AND H(p) > lowinfo_entropy   (opaque IDs: /video/x8bk2a1)
  disagree  : |p_lexical - p_semantic| > disagreement          (the two views contradict each other)
  audit     : a random sample of every high-volume URL template, even when confident - because the
              biggest assumptions (e.g. 'realtor.com search pages are relevant') deserve verification.

Candidates are ranked by value of information   VOI = w_norm * max(H(p), |p_lex-p_emb|)
and capped per URL template (representatives, NOT proxies: every URL keeps its own score).
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from .scoring import entropy_bits, UrlScore


def build_queue(urls: list[str], weights: np.ndarray, sources: list[str], scores: list[UrlScore],
                cfg: dict, seed: int = 7) -> pd.DataFrame:
    cc = cfg["crawl"]
    rng = np.random.default_rng(seed)
    p = np.array([s.p for s in scores])
    H = entropy_bits(p)
    dis = np.array([abs(s.p_lex - s.p_emb) for s in scores])
    lowinfo = np.array([s.n_informative < cc["min_informative_tokens"] for s in scores])
    reasons = [[] for _ in urls]
    for i in range(len(urls)):
        if H[i] > cc["entropy_trigger"]:
            reasons[i].append("ambiguous")
        if lowinfo[i] and H[i] > cc["lowinfo_entropy"]:
            reasons[i].append("low_info")
        if dis[i] > cc["disagreement"]:
            reasons[i].append("disagree")
    w_norm = weights / weights.mean()
    voi = w_norm * np.maximum(H, dis)
    df = pd.DataFrame({"url": urls, "source": sources, "template": [s.template for s in scores],
                       "p_url": p, "w": weights, "voi": voi, "reasons": reasons})

    # audit sample for high-volume templates
    tot = weights.sum()
    audit_rows = []
    for tmpl, g in df.groupby("template"):
        if g.w.sum() / tot >= cc.get("audit_share", 0.03):
            n = min(len(g), cc.get("audit_n", 12))
            audit_rows.extend(rng.choice(g.index.values, size=n, replace=False))
    for i in audit_rows:
        reasons[i].append("audit")
    df["reasons"] = reasons
    cand = df[df.reasons.map(len) > 0].copy()
    cand["is_audit"] = cand.reasons.map(lambda r: "audit" in r)
    cand = cand.sort_values(["is_audit", "voi"], ascending=[False, False])

    # per-template cap, then global budget
    taken, per_t = [], {}
    for idx, row in cand.iterrows():
        t = row.template
        cap = cc.get("audit_n", 12) if row.is_audit else cc["per_template_cap"]
        if per_t.get(t, 0) >= cap:
            continue
        per_t[t] = per_t.get(t, 0) + 1
        taken.append(idx)
        if len(taken) >= cc["budget"]:
            break
    q = cand.loc[taken].copy()
    q["reasons"] = q.reasons.map(",".join)
    return q[["url", "source", "template", "p_url", "w", "voi", "reasons"]].reset_index(drop=True)
