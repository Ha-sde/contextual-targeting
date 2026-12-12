"""Entry-level decisions for Tasks 2 and 3 - ONE model for both.

Both logs form one universe of observed URLs.  They are loaded into a path trie; every node is a
candidate target-list entry (the matching rule says an entry = a '/'-boundary prefix).  We pick the
set of nodes (an antichain / "cut" of the trie) that maximises expected utility, then
    recommendations = diff(optimal cut, current list).

Utility of covering node X with one entry   (w = sampled_count, p = P(relevant), V = 1)
    U_obs(X) = sum_i w_i * ( p_i*V - (1-p_i)*C )               C = V * p*/(1-p*)   (bid iff p > p*)
Asymmetric thresholds (hysteresis, avoids flip-flopping):
    NEW entries are judged at  p* = policy.p_star        (default 0.70 = 'relevant' band)
    EXISTING entries are kept down to review_floor       (default 0.40 = bottom of 'review' band)
Unseen traffic: logs are top-URL samples.  Covering a node with >=2 observed branches also captures
unseen pages beneath it, valued at the node's observed mean:  value = (1+u) * U_obs.
New entries must additionally pass statistical gates (distinct-URL counts + Wilson lower bound) so a
couple of lucky pages cannot promote a whole section/site.

    f(node) = max( cover_value(node) ,  sum_children f(child) )     (ties -> the more specific children)
"""
from __future__ import annotations
import math
import sys
from dataclasses import dataclass, field
import numpy as np
import pandas as pd

from .matching import TargetMatcher, entry_level, prefixes

sys.setrecursionlimit(10000)


def wilson_bounds(k: float, n: float, z: float) -> tuple[float, float]:
    """Wilson score interval for a proportion (n = number of distinct URLs, k = relevant ones)."""
    if n <= 0:
        return 0.0, 1.0
    ph = k / n
    d = 1 + z * z / n
    c = ph + z * z / (2 * n)
    s = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n))
    return max(0.0, (c - s) / d), min(1.0, (c + s) / d)


def kish_n_eff(w: np.ndarray) -> float:
    """Kish effective sample size under unequal weights (an approximation - see WRITEUP)."""
    return float(w.sum() ** 2 / (w ** 2).sum()) if len(w) else 0.0


@dataclass
class Node:
    key: str
    depth: int
    n: int = 0
    W: float = 0.0
    Swp: float = 0.0
    k_rel_ok: int = 0          # relevant URLs, excluding crawl_failed (they cannot support an ADD)
    n_failed: int = 0
    n_match: int = 0
    W_match: float = 0.0
    Swp_match: float = 0.0
    k_rel_match: int = 0
    n_miss: int = 0
    W_miss: float = 0.0
    is_url: bool = False
    url_p: float = 0.0
    url_failed: bool = False
    children: list = field(default_factory=list)
    sumsq_w: float = 0.0

    @property
    def S(self) -> float:
        return self.Swp / self.W if self.W else 0.0

    @property
    def branches(self) -> int:
        return len(self.children) + (1 if self.is_url else 0)


def build_trie(df: pd.DataFrame, p_star: float) -> dict[str, Node]:
    """df columns: url, w, p, src ('match'|'miss'), failed(bool)."""
    nodes: dict[str, Node] = {}
    for url, w, p, src, failed in zip(df.url, df.w, df.p, df.src, df.failed):
        rel = round(100 * p) >= round(100 * p_star)
        for pre in prefixes(url):
            nd = nodes.get(pre)
            if nd is None:
                nd = nodes[pre] = Node(pre, pre.count("/"))
            nd.n += 1
            nd.W += w
            nd.Swp += w * p
            nd.sumsq_w += w * w
            if rel and not failed:
                nd.k_rel_ok += 1
            nd.n_failed += int(failed)
            if src == "match":
                nd.n_match += 1; nd.W_match += w; nd.Swp_match += w * p; nd.k_rel_match += int(rel)
            else:
                nd.n_miss += 1; nd.W_miss += w
            if pre == url:
                nd.is_url, nd.url_p, nd.url_failed = True, p, bool(failed)
    for key, nd in nodes.items():
        if "/" in key:
            nodes[key.rsplit("/", 1)[0]].children.append(key)
    return nodes


def node_level(nd: Node) -> str:
    if nd.depth == 0:
        return "site"
    if nd.n == 1 and nd.is_url and not nd.children:
        return "page"
    return "section"


class Optimiser:
    def __init__(self, nodes: dict[str, Node], targets: set[str], cfg: dict):
        self.nodes, self.targets = nodes, targets
        a, pol = cfg["aggregate"], cfg["policy"]
        self.V = pol["value_relevant"]
        self.p_star, self.floor = pol["p_star"], pol["review_floor"]
        self.C_new = self.V * self.p_star / (1 - self.p_star)
        self.C_keep = self.V * self.floor / (1 - self.floor)
        self.lam, self.u, self.z = a["lambda_add"], a["unseen_uplift"], a["wilson_z"]
        self.gate = {"site": a["site"], "section": a["section"]}
        self.memo: dict[str, tuple[float, list[str]]] = {}

    def U(self, nd: Node, C: float) -> float:
        return self.V * nd.Swp - C * (nd.W - nd.Swp)

    def eligible_new(self, nd: Node) -> bool:
        lvl = node_level(nd)
        if lvl == "page":
            return (not nd.url_failed) and round(100 * nd.url_p) >= round(100 * self.p_star)
        if nd.n < 2:
            return False
        g = self.gate[lvl]
        lb, _ = wilson_bounds(nd.k_rel_ok, nd.n, self.z)
        return nd.n >= g["min_urls"] and lb >= g["wilson_lb"] and nd.S >= self.p_star

    def cover_value(self, nd: Node):
        inc = nd.key in self.targets
        if not inc and not self.eligible_new(nd):
            return None
        C = self.C_keep if inc else self.C_new
        f = (1 + self.u) if nd.branches >= 2 else 1.0
        return f * self.U(nd, C) - (0.0 if inc else self.lam)

    def solve(self, key: str):
        if key in self.memo:
            return self.memo[key]
        nd = self.nodes[key]
        cv, cs = 0.0, []
        for c in nd.children:
            v, s = self.solve(c)
            cv += v
            cs += s
        own = self.cover_value(nd)
        res = (own, [key]) if own is not None and own > cv + 1e-9 else (cv, cs)
        self.memo[key] = res
        return res

    def optimal_cut(self) -> set[str]:
        cut: list[str] = []
        for key, nd in self.nodes.items():
            if nd.depth == 0:
                cut += self.solve(key)[1]
        return set(cut)


def diff_cut(cut: set[str], nodes: dict[str, Node], targets: set[str]):
    """-> (adds, removes).  Incumbents under a chosen ancestor are redundant, not removals."""
    adds = sorted(cut - targets)
    removes = []
    for t in targets:
        if t not in nodes or t in cut:
            continue
        if any(a in cut for a in prefixes(t) if a != t):
            continue
        removes.append(t)
    return adds, sorted(removes)


def simulate(df: pd.DataFrame, targets: set[str], p_star: float) -> dict:
    """Score-based what-if on the OBSERVED universe: matched volume, relevant share, relevant captured."""
    m = TargetMatcher(targets)
    matched = np.array([m.longest(u) is not None for u in df.url])
    rel = np.array([round(100 * p) >= round(100 * p_star) for p in df.p])
    w = df.w.values
    bid_w = w[matched].sum()
    return {
        "urls_matched": int(matched.sum()), "volume_matched": float(bid_w),
        "precision_vol": float(w[matched & rel].sum() / bid_w) if bid_w else 0.0,
        "relevant_volume_captured": float(w[matched & rel].sum()),
        "recall_vol": float(w[matched & rel].sum() / w[rel].sum()) if w[rel].sum() else 0.0,
        "irrelevant_volume_bought": float(w[matched & ~rel].sum()),
    }
