"""Invariants on the generated deliverables (run `make run` first; skipped if outputs are missing)."""
import pathlib, pandas as pd, pytest
from ctfl.matching import TargetMatcher

O = pathlib.Path("outputs")
pytestmark = pytest.mark.skipif(not (O / "recommendations.csv").exists(), reason="run the pipeline first")

def test_schemas_and_row_counts():
    m = pd.read_csv(O / "scored_matches.csv"); s = pd.read_csv(O / "scored_misses.csv"); r = pd.read_csv(O / "recommendations.csv")
    assert list(m.columns) == ["url", "score", "scored_from", "reason", "matched_target"]
    assert list(s.columns) == ["url", "score", "scored_from", "reason"]
    assert list(r.columns) == ["target", "action", "level", "score", "url_count", "sampled_count", "reason"]
    assert len(m) == 10000 and len(s) == 10000
    assert set(m.scored_from) | set(s.scored_from) <= {"url", "crawl", "crawl_failed"}
    assert m.score.between(0, 100).all() and s.score.between(0, 100).all() and r.score.between(0, 100).all()
    assert m.reason.notna().all() and s.reason.notna().all()
    assert set(r.action) <= {"add", "remove"} and set(r.level) <= {"site", "section", "page"}

def test_urls_exactly_as_in_inputs_and_matched_target_is_longest():
    m = pd.read_csv(O / "scored_matches.csv"); src = pd.read_csv("data/match_log.csv")
    assert list(m.url) == list(src.url)
    mt = TargetMatcher(pd.read_csv("data/target_list.csv").target)
    assert all(mt.longest(u) == t for u, t in zip(m.url, m.matched_target))

def test_recommendation_validity():
    r = pd.read_csv(O / "recommendations.csv"); t = set(pd.read_csv("data/target_list.csv").target)
    assert set(r[r.action == "remove"].target) <= t, "removals must already be on the list"
    assert not (set(r[r.action == "add"].target) & t), "adds must be new"
    assert r.target.is_unique

def test_counts_match_the_matching_rule():
    r = pd.read_csv(O / "recommendations.csv")
    m = pd.read_csv("data/match_log.csv"); s = pd.read_csv("data/miss_log.csv")
    for _, row in r.iterrows():
        pool = m if row.action == "remove" else s
        sel = pool[(pool.url == row.target) | pool.url.str.startswith(row.target + "/")]
        assert row.url_count == len(sel) and row.sampled_count == sel.sampled_count.sum(), row.target

def test_applying_recommendations_removes_no_relevant_url_that_adds_do_not_restore():
    r = pd.read_csv(O / "recommendations.csv"); t = set(pd.read_csv("data/target_list.csv").target)
    new = (t - set(r[r.action == "remove"].target)) | set(r[r.action == "add"].target)
    m = pd.read_csv(O / "scored_matches.csv"); mt = TargetMatcher(new)
    lost = m[(m.score >= 70) & m.url.map(lambda u: mt.longest(u) is None)]
    assert len(lost) <= 0.01 * (m.score >= 70).sum(), f"{len(lost)} relevant matched URLs would stop matching"
