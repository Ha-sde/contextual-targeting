"""Cut -> recommendations.csv (+ a richer recommendations_detail.csv for analysis)."""
from __future__ import annotations
import numpy as np
import pandas as pd

from .aggregate import (Node, Optimiser, build_trie, diff_cut, node_level, wilson_bounds)
from .matching import prefixes


def _examples(df: pd.DataFrame, key: str, k: int = 2) -> str:
    m = df[(df.url == key) | df.url.str.startswith(key + "/")]
    top = m.assign(v=m.w * m.p).sort_values("v", ascending=False).head(k)
    return "; ".join(u if len(u) < 70 else u[:67] + "..." for u in top.url)


def recommend(df: pd.DataFrame, targets: set[str], cfg: dict):
    """df: url, w, p, src, failed.  Returns (recs, detail, cut, nodes)."""
    pol, ag = cfg["policy"], cfg["aggregate"]
    z = ag["wilson_z"]
    nodes = build_trie(df, pol["p_star"])
    opt = Optimiser(nodes, targets, cfg)
    cut = opt.optimal_cut()
    adds, removes = diff_cut(cut, nodes, targets)

    # ---- removals (ignore trivial waste; their descendants' adds are then covered by the kept incumbent)
    rem_rows, kept_back = [], set()
    for t in removes:
        nd = nodes[t]
        waste = nd.W_match - nd.Swp_match
        if nd.n_match == 0 or waste < ag["min_remove_sampled"]:
            kept_back.add(t)
            continue
        rem_rows.append((t, nd, waste))
    removed = {t for t, _, _ in rem_rows}
    adds = [a for a in adds if not any(a.startswith(r + "/") for r in kept_back)]

    rows, det = [], []
    for t, nd, waste in sorted(rem_rows, key=lambda x: -x[2]):
        lvl = node_level(nd)
        rel_share = nd.k_rel_match / nd.n_match
        kids = sorted([c for c in cut if c.startswith(t + "/")], key=lambda c: -nodes[c].W)
        S = int(round(100 * nd.Swp_match / nd.W_match))
        kept = [c for c in kids if c in targets]
        newk = [c for c in kids if c not in targets]
        if kids:
            parts = []
            if kept:
                parts.append(f"{len(kept)} narrower entries already on the list stay (e.g. {kept[0]})")
            if newk:
                parts.append(f"add {len(newk)} narrower {'entry' if len(newk)==1 else 'entries'} (e.g. {newk[0]})")
            tail = " Split: " + "; ".join(parts) + "."
        else:
            tail = " No relevant sub-section found: remove outright."
        reason = (f"Brings in {nd.n_match} matched URLs (sampled {nd.W_match:.0f}); only {rel_share:.0%} are relevant "
                  f"(score>={round(100*pol['p_star'])}); volume-weighted score {S}; wasted volume ~{waste:.0f}.{tail}")
        lb, ub = wilson_bounds(nd.k_rel_match, nd.n_match, z)
        rows.append(dict(target=t, action="remove", level=lvl, score=S, url_count=nd.n_match,
                         sampled_count=int(round(nd.W_match)), reason=reason))
        det.append(dict(target=t, action="remove", level=lvl, priority=waste, n_urls=nd.n_match, W=nd.W_match,
                        rel_share=rel_share, wilson_lb=lb, wilson_ub=ub, mean_score=S, waste=waste,
                        retained_via_children=sum(nodes[c].W_match for c in kids), n_children_added=len(kids)))

    add_rows = []
    for a in adds:
        nd = nodes[a]
        lvl = node_level(nd)
        lb, ub = wilson_bounds(nd.k_rel_ok, nd.n, z)
        S = int(round(100 * nd.S))
        repl = next((x for x in prefixes(a) if x in removed and x != a), None)
        rel_vol = nd.Swp
        add_rows.append((a, nd, lvl, lb, ub, S, repl, rel_vol))
    # cap pure-miss page additions (keep every split-retaining page)
    pure_pages = sorted([r for r in add_rows if r[2] == "page" and r[1].n_miss > 0 and r[6] is None],
                        key=lambda r: -r[7])
    drop = {r[0] for r in pure_pages[ag["max_page_adds"]:]}
    for a, nd, lvl, lb, ub, S, repl, rel_vol in sorted(add_rows, key=lambda r: -r[7]):
        if a in drop:
            continue
        if lvl == "page":
            if repl:
                reason = (f"Relevant page (score {S}) that currently matches via {repl}; re-added as a page entry "
                          f"so it keeps matching after that entry is removed.")
            else:
                reason = (f"Single relevant page found in the miss log (score {S}); too few relevant siblings "
                          f"in the logs to justify a section entry.")
        else:
            reason = (f"{nd.n} observed URLs, {nd.k_rel_ok} relevant ({nd.k_rel_ok/nd.n:.0%}); Wilson lower bound {lb:.2f}; "
                      f"volume-weighted score {S}; e.g. {_examples(df, a, 2)}")
        if repl:
            reason += f" Keeps {nd.n_match} currently-matched URLs (sampled {nd.W_match:.0f}) after removing {repl}."
        rows.append(dict(target=a, action="add", level=lvl, score=S, url_count=nd.n_miss,
                         sampled_count=int(round(nd.W_miss)), reason=reason))
        det.append(dict(target=a, action="add", level=lvl, priority=rel_vol, n_urls=nd.n, W=nd.W,
                        rel_share=nd.k_rel_ok / nd.n, wilson_lb=lb, wilson_ub=ub, mean_score=S, waste=nd.W - nd.Swp,
                        retained_via_children=nd.W_match, n_children_added=0))
    recs = pd.DataFrame(rows, columns=["target", "action", "level", "score", "url_count", "sampled_count", "reason"])
    detail = pd.DataFrame(det)
    final_adds = set(recs[recs.action == "add"].target)
    final_removes = set(recs[recs.action == "remove"].target)
    return recs, detail, cut, nodes, final_adds, final_removes


def watchlist(nodes, targets: set[str], cut: set[str], cfg: dict, min_sampled: float = 100.0):
    """Irrelevant sub-sections inside entries we KEEP.  Not split because the model judges the unseen relevant
    traffic lost by splitting to outweigh the waste saved - but a media buyer should still see them."""
    floor = cfg["policy"]["review_floor"]
    rows = []
    for t in sorted(targets & cut):
        nd = nodes.get(t)
        if nd is None or nd.branches < 2:
            continue
        for c in nd.children:
            ch = nodes[c]
            if ch.S < floor and ch.W >= min_sampled:
                rows.append(dict(kept_entry=t, subsection=c, urls=ch.n, sampled_count=int(round(ch.W)),
                                 mean_score=int(round(100 * ch.S)),
                                 share_of_entry_volume=round(ch.W / nd.W, 4),
                                 note="irrelevant sub-section inside a kept entry; not split because splitting forfeits unseen relevant traffic"))
    return pd.DataFrame(rows).sort_values("sampled_count", ascending=False) if rows else pd.DataFrame(
        columns=["kept_entry", "subsection", "urls", "sampled_count", "mean_score", "share_of_entry_volume", "note"])
