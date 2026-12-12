import copy, yaml, pandas as pd
from ctfl.crawler import Cache, CrawlResult
from ctfl.run import run

def test_crawl_results_flow_into_outputs(tmp_path):
    cfg = yaml.safe_load(open("config.yaml"))
    cfg["paths"]["cache_db"] = str(tmp_path / "c.sqlite"); cfg["paths"]["calibration"] = str(tmp_path / "none.json")
    cfg["paths"]["gold_labels"] = str(tmp_path / "none.csv")
    q = pd.read_csv("outputs/crawl_queue.csv")
    ok_url, bad_url, thin_url = q.url[0], q.url[1], q.url[2]
    c = Cache(cfg["paths"]["cache_db"])
    c.put(CrawlResult(ok_url, "ok", 200, "Kitchen remodel ideas", "Kitchen remodel", "Renovation tips for homeowners",
                      "Cabinets, countertops, flooring and a full kitchen renovation guide for your home. " * 6, "", ok_url))
    c.put(CrawlResult(bad_url, "dead", 404))
    c.put(CrawlResult(thin_url, "ok", 200, "x", "", "", "short", "", thin_url))      # too little text -> failed
    out = tmp_path / "out"
    meta = run(cfg, crawl=False, out_dir=str(out))
    allsc = pd.concat([pd.read_csv(out / "scored_matches.csv"), pd.read_csv(out / "scored_misses.csv")]).set_index("url")
    assert allsc.loc[ok_url, "scored_from"] == "crawl" and allsc.loc[ok_url, "reason"].startswith("Page:")
    assert allsc.loc[bad_url, "scored_from"] == "crawl_failed" and "Crawl failed (dead 404)" in allsc.loc[bad_url, "reason"]
    assert allsc.loc[thin_url, "scored_from"] == "crawl_failed"
    assert meta["scored_from_counts"]["crawl"] == 1 and meta["scored_from_counts"]["crawl_failed"] == 2
    cr = pd.read_csv(out / "crawl_results.csv"); assert len(cr) == 3
