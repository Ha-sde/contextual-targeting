import math, yaml
import numpy as np, pandas as pd
import pytest
from ctfl.matching import TargetMatcher, prefixes
from ctfl.urlparse import parse_url, classify_token, split_domain, make_template
from ctfl.aggregate import wilson_bounds, build_trie, Optimiser, diff_cut, node_level, kish_n_eff

CFG = yaml.safe_load(open("config.yaml"))


# ---- matching rule (examples straight from the assignment text) -------------------------------------
def test_prefixes():
    assert list(prefixes("a.com/b/c")) == ["a.com", "a.com/b", "a.com/b/c"]

def test_site_section_page_matching():
    m = TargetMatcher(["example.com/real-estate", "news.example.com", "example.com/p/first-home"])
    assert m.longest("example.com/real-estate/2026/11/first-home") == "example.com/real-estate"
    assert m.longest("example.com/real-estate") == "example.com/real-estate"      # whole URL
    assert m.longest("example.com/real-estate-agents") is None                   # must end at '/'
    assert m.longest("example.com/sports/nfl-scores") is None
    assert m.longest("news.example.com/x") == "news.example.com"
    assert m.longest("example.com/p/first-home") == "example.com/p/first-home"
    assert m.longest("example.com/p/other") is None

def test_longest_of_overlapping():
    m = TargetMatcher(["example.com", "example.com/real-estate"])
    assert m.all_matches("example.com/real-estate/x") == ["example.com", "example.com/real-estate"]
    assert m.longest("example.com/real-estate/x") == "example.com/real-estate"

def test_subdomains_are_separate_sites():
    assert TargetMatcher(["example.com"]).longest("news.example.com/a") is None


# ---- URL parsing ------------------------------------------------------------------------------------
def test_token_classes():
    assert classify_token("2026") == "year"
    assert classify_token("a74471010") == "id"
    assert classify_token("x8bk2a1") == "id"
    assert classify_token("g316") == "id"
    assert classify_token("deadbeefcafe1234") == "hash"
    assert classify_token("401k") == "word"
    assert classify_token("kitchen") == "word"

def test_glued_domain_and_path_words():
    p = parse_url("realtor.com/realestateandhomes-search/chippewa-falls_wi")
    assert {"real", "estate", "homes"} <= set(p.path_tokens)
    assert p.state_codes == ["wi"]
    assert parse_url("natashaskitchen.com/x-y").domain_tokens == ["natasha", "kitchen"]

def test_opaque_and_template():
    p = parse_url("dailymotion.com/video/xbyjhr6")
    assert p.opaque and p.n_informative == 0 and p.n_ids == 1
    assert parse_url("realtor.com/realestateandhomes-search/denver_co").template == "realtor.com/realestateandhomes-search/{city_st}"

def test_cctld_and_multi_suffix():
    assert split_domain("rightmove.co.uk")[2] == "uk"
    assert parse_url("remax.ca/on/windsor").cctld == "ca"
    assert parse_url("example.com/x").cctld is None
    assert parse_url("homes.us/x").cctld is None


# ---- statistics -------------------------------------------------------------------------------------
def test_wilson_known_values():
    lb, ub = wilson_bounds(8, 10, 1.96)               # textbook: 0.490 - 0.943
    assert lb == pytest.approx(0.490, abs=0.005) and ub == pytest.approx(0.943, abs=0.005)
    assert wilson_bounds(0, 0, 1.645) == (0.0, 1.0)
    assert wilson_bounds(10, 10, 1.645)[1] == pytest.approx(1.0)

def test_wilson_penalises_small_n():
    assert wilson_bounds(3, 3, 1.645)[0] < wilson_bounds(30, 30, 1.645)[0]

def test_kish():
    assert kish_n_eff(np.array([1, 1, 1, 1.0])) == pytest.approx(4)
    assert kish_n_eff(np.array([100, 1, 1, 1.0])) < 1.2


# ---- tree-cut on a toy problem with a known answer -----------------------------------------------
def _df(rows):
    return pd.DataFrame(rows, columns=["url", "w", "p", "src", "failed"])

def test_split_site_keep_good_section():
    rows = [("big.com/homes/a%d" % i, 10, 0.95, "match", False) for i in range(20)] + \
           [("big.com/recipes/r%d" % i, 10, 0.02, "match", False) for i in range(20)]
    df = _df(rows)
    nodes = build_trie(df, 0.7)
    opt = Optimiser(nodes, {"big.com"}, CFG)
    adds, removes = diff_cut(opt.optimal_cut(), nodes, {"big.com"})
    assert removes == ["big.com"] and adds == ["big.com/homes"]

def test_keep_mostly_good_site():
    rows = [("big.com/homes/a%d" % i, 10, 0.95, "match", False) for i in range(60)] + \
           [("big.com/recipes/r%d" % i, 10, 0.02, "match", False) for i in range(1)]
    nodes = build_trie(_df(rows), 0.7)
    adds, removes = diff_cut(Optimiser(nodes, {"big.com"}, CFG).optimal_cut(), nodes, {"big.com"})
    assert adds == [] and removes == []                 # tiny waste is not worth splitting

def test_remove_entirely_irrelevant_site():
    rows = [("bad.com/x%d" % i, 10, 0.03, "match", False) for i in range(15)]
    nodes = build_trie(_df(rows), 0.7)
    adds, removes = diff_cut(Optimiser(nodes, {"bad.com"}, CFG).optimal_cut(), nodes, {"bad.com"})
    assert removes == ["bad.com"] and adds == []

def test_two_lucky_pages_do_not_promote_a_section():
    rows = [("new.com/a/p1", 10, 0.95, "miss", False), ("new.com/a/p2", 10, 0.95, "miss", False)]
    nodes = build_trie(_df(rows), 0.7)
    adds, _ = diff_cut(Optimiser(nodes, set(), CFG).optimal_cut(), nodes, set())
    assert adds == ["new.com/a/p1", "new.com/a/p2"]     # pages, not the section / site

def test_large_clean_cluster_is_promoted_to_section():
    rows = [("new.com/homes/p%d" % i, 10, 0.92, "miss", False) for i in range(12)] + \
           [("new.com/sports/s%d" % i, 10, 0.02, "miss", False) for i in range(12)]
    nodes = build_trie(_df(rows), 0.7)
    adds, _ = diff_cut(Optimiser(nodes, set(), CFG).optimal_cut(), nodes, set())
    assert adds == ["new.com/homes"] and node_level(nodes["new.com/homes"]) == "section"

def test_failed_crawl_cannot_support_an_add():
    nodes = build_trie(_df([("new.com/a/p1", 10, 0.95, "miss", True)]), 0.7)
    adds, _ = diff_cut(Optimiser(nodes, set(), CFG).optimal_cut(), nodes, set())
    assert adds == []


# ---- scoring behaviour (keyword traps) ----------------------------------------------------------------
@pytest.fixture(scope="module")
def scorer():
    from ctfl.scoring import Scorer
    t = pd.read_csv("tests/trap_urls.csv")
    logs = list(pd.read_csv("data/match_log.csv").url) + list(pd.read_csv("data/miss_log.csv").url)
    return Scorer(CFG).fit(logs + t.url.tolist())

def test_trap_set_hard_cases(scorer):
    t = pd.read_csv("tests/trap_urls.csv")
    sc = {u: s.score for u, s in zip(t.url, scorer.score_urls(t.url.tolist()))}
    must_low = ["natashaskitchen.com/lemon-chicken-pasta", "si.com/mlb/home-run-derby-results",
                "cnn.com/politics/house-of-representatives-vote-budget", "loopnet.com/commercial-real-estate/office-space-for-lease",
                "rightmove.co.uk/property-for-sale/london.html", "zillow.com/rentals/austin-tx"]
    must_high = ["zillow.com/homes/for_sale/austin-tx", "bankrate.com/mortgages/current-mortgage-rates",
                 "barndominiumlife.com/3-bedroom-barndominium-floor-plans"]
    assert all(sc[u] < 40 for u in must_low) and all(sc[u] >= 70 for u in must_high)

def test_trap_pass_rate(scorer):
    from ctfl.report import trap_results
    t = trap_results(scorer)
    assert t["pass"].mean() >= 0.9

def test_score_is_integer_0_100_with_reason(scorer):
    for s in scorer.score_urls(["a.com/x", "realtor.com/realestateandhomes-search/denver_co"]):
        assert isinstance(s.score, int) and 0 <= s.score <= 100 and s.reason

def test_content_rescoring_moves_score(scorer):
    us = scorer.score_urls(["dailymotion.com/video/x8bk2a1"])[0]
    res = scorer.score_content(us, "How to remodel your kitchen", "Kitchen remodel", "Kitchen renovation ideas for homeowners, cabinets and countertops",
                               "Planning a kitchen remodel? Compare cabinets, countertops and flooring before you renovate your home. " * 5)
    assert res and res[0] > us.p + 0.2
