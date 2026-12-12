"""Gold-set tooling (the ONLY source of ground truth in this project).

  python -m ctfl.gold sample      -> gold/gold_to_label.csv  (stratified, shows NO model score)
  python -m ctfl.gold evaluate    -> metrics on the held-out half; add --fit to fit Platt calibration on the
                                     calibration half and write outputs/calibration.json (re-run the pipeline after)

Labelling rule: OPEN THE PAGE and label the page itself (1 = a home-builder media buyer would want the ad
there; 0 = not; leave blank / '?' if the page is dead or you cannot tell).  Do not label from the URL - that
would just re-measure the URL-only score against itself.

Split: md5(url) parity -> even = calibration half, odd = evaluation half.  Pseudo-labels never enter either.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd

from .config import load_config


def _half(url: str) -> str:
    return "cal" if int(hashlib.md5(url.encode()).hexdigest(), 16) % 2 == 0 else "eval"


def make_sample(cfg: dict, n: int = 200, seed: int = 13) -> Path:
    out = Path(cfg["paths"]["out_dir"])
    m = pd.read_csv(out / "scored_matches.csv").assign(src="match")
    s = pd.read_csv(out / "scored_misses.csv").assign(src="miss")
    d = pd.concat([m, s], ignore_index=True)
    d["band"] = np.where(d.score >= 70, "hi", np.where(d.score >= 40, "mid", "lo"))
    quota = {"hi": int(n * .40), "mid": int(n * .30), "lo": n - int(n * .40) - int(n * .30)}
    rng = np.random.default_rng(seed)
    picks = []
    for b, q in quota.items():
        g = d[d.band == b]
        per = {k: g[g.src == k] for k in ("match", "miss")}
        take_m = min(len(per["match"]), q // 2); take_s = min(len(per["miss"]), q - take_m)
        take_m = min(len(per["match"]), q - take_s)
        for k, t in (("match", take_m), ("miss", take_s)):
            if t > 0:
                picks.append(per[k].sample(t, random_state=int(rng.integers(1e9))))
    g = pd.concat(picks).sample(frac=1, random_state=seed)
    path = Path("gold/gold_to_label.csv"); path.parent.mkdir(exist_ok=True)
    g[["url"]].assign(label="", notes="").to_csv(path, index=False)
    return path


def _fbeta(tp, fp, fn, beta=0.5):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    b2 = beta * beta
    f = (1 + b2) * p * r / (b2 * p + r) if (b2 * p + r) else 0.0
    return p, r, f


def _logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def evaluate_gold(df: pd.DataFrame, cfg: dict, write_calibration: bool = False):
    """df needs columns url, p.  Returns a markdown string (or a message when labels are missing)."""
    path = Path(cfg["paths"]["gold_labels"])
    if not path.exists():
        return ("No `gold/gold_labels.csv` yet. Run `python -m ctfl.gold sample`, label `gold/gold_to_label.csv` by "
                "opening each page (1/0), save it as `gold/gold_labels.csv`, then `make gold-eval`.")
    g = pd.read_csv(path)
    g["label"] = pd.to_numeric(g["label"], errors="coerce")
    g = g.dropna(subset=["label"]); g = g[g.label.isin([0, 1])]
    g = g.merge(df[["url", "p"]], on="url", how="inner")
    if len(g) < 30:
        return f"Only {len(g)} usable labels - need >= 30 (aim for ~200)."
    g["half"] = g.url.map(_half)
    cal, ev = g[g.half == "cal"], g[g.half == "eval"]
    lines = [f"{len(g)} labelled URLs ({len(cal)} calibration / {len(ev)} evaluation); "
             f"prevalence of relevant = {g.label.mean():.0%}."]
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score, brier_score_loss
    # undo any calibration currently applied so Platt is always fitted on the raw fused logit
    from .scoring import Calibrator
    c0 = Calibrator.load(cfg["paths"]["calibration"])
    raw = lambda p: (_logit(np.asarray(p)) - c0.B) / c0.A
    p_eval = ev.p.values
    if write_calibration and cal.label.nunique() == 2 and cal.label.sum() >= 8 and (1 - cal.label).sum() >= 8:
        lr = LogisticRegression(C=1e6).fit(raw(cal.p.values).reshape(-1, 1), cal.label.values)
        A, B = float(lr.coef_[0][0]), float(lr.intercept_[0])
        Path(cfg["paths"]["calibration"]).write_text(json.dumps({"A": A, "B": B, "n_cal": int(len(cal))}))
        lines.append(f"Platt calibration fitted on calibration half: A={A:.3f}, B={B:.3f} -> re-run the pipeline to apply.")
        p_eval = 1 / (1 + np.exp(-(A * raw(ev.p.values) + B)))
    y = ev.label.values
    if len(ev) < 10 or len(set(y)) < 2:
        return "\n".join(lines + ["Evaluation half too small / single-class to report metrics."])
    # threshold chosen on the CALIBRATION half (F0.5), reported on the EVALUATION half
    ths = np.arange(0.30, 0.91, 0.05)
    def f_at(df_, th, pcol):
        yy, pp = df_.label.values, pcol
        tp = int(((pp >= th) & (yy == 1)).sum()); fp = int(((pp >= th) & (yy == 0)).sum()); fn = int(((pp < th) & (yy == 1)).sum())
        return _fbeta(tp, fp, fn)
    best_th = max(ths, key=lambda t: f_at(cal, t, cal.p.values)[2]) if len(cal) else 0.7
    rows = []
    for name, th in (("configured p*", cfg["policy"]["p_star"]), ("review floor", cfg["policy"]["review_floor"]),
                     ("best-F0.5 on calibration half", float(best_th))):
        p, r, f = f_at(ev, th, p_eval)
        rows.append({"threshold": name, "value": round(th, 2), "precision": round(p, 3), "recall": round(r, 3), "F0.5": round(f, 3)})
    lines.append(f"\nEvaluation half: ROC-AUC = {roc_auc_score(y, p_eval):.3f}, Brier = {brier_score_loss(y, p_eval):.3f}\n")
    lines.append(pd.DataFrame(rows).to_markdown(index=False))
    bins = pd.cut(p_eval, [0, .2, .4, .6, .8, 1.0], include_lowest=True)
    rel = pd.DataFrame({"bin": bins, "p": p_eval, "y": y}).groupby("bin", observed=True).agg(n=("y", "size"), mean_pred=("p", "mean"), frac_relevant=("y", "mean")).round(3)
    lines.append("\nReliability (evaluation half):\n\n" + rel.reset_index().to_markdown(index=False))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["sample", "evaluate"])
    ap.add_argument("--config", default="config.yaml"); ap.add_argument("--fit", action="store_true")
    a = ap.parse_args(); cfg = load_config(a.config)
    if a.cmd == "sample":
        print("wrote", make_sample(cfg)); return
    out = Path(cfg["paths"]["out_dir"])
    d = pd.concat([pd.read_csv(out / "scored_matches.csv"), pd.read_csv(out / "scored_misses.csv")])
    d["p"] = d.score / 100.0
    print(evaluate_gold(d, cfg, write_calibration=a.fit))


if __name__ == "__main__":
    main()
