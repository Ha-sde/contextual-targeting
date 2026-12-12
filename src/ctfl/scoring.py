"""Relevance scoring: two independent views fused in logit space.

  View A (lexical)  : weighted term evidence from the URL words      -> logit_lex  (lexicon.py)
  View B (semantic) : similarity to positive vs negative prototypes  -> logit_emb  (SBERT or TF-IDF)
  Fusion            : hand-set weighted average of the two logits (+ geography evidence), optional Platt
                      calibration fitted ONLY on the gold calibration half (never on pseudo-labels).

  logit = (w_lex*logit_lex + w_emb*logit_emb)/(w_lex+w_emb) + G_geo
  p     = sigmoid(A*logit + B)          (A=1, B=0 until calibrated)
  score = round(100*p)
"""
from __future__ import annotations
import json
import math
import re
import logging
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np

from .lexicon import (Lexicon, geo_evidence, PROTOTYPES_POS, PROTOTYPES_NEG)
from .urlparse import ParsedURL, parse_url

log = logging.getLogger(__name__)


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-np.asarray(x, dtype=float)))


def entropy_bits(p):
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return -(p * np.log2(p) + (1 - p) * np.log2(1 - p))


# ---------------------------------------------------------------------------- semantic view
def _phrases(proto: dict[str, str]) -> list[tuple[str, str]]:
    return [(name, ph.strip()) for name, txt in proto.items() for ph in txt.split(",") if ph.strip()]


class EmbedView:
    """cos-similarity of text to positive / negative topic prototypes.

    backend 'sbert' : sentence-transformers (preferred; truly semantic)
    backend 'tfidf' : char n-gram TF-IDF (offline fallback; weaker, closer to lexical)
    The backend actually used is recorded in run_metadata.json.
    """

    def __init__(self, cfg: dict):
        sc = cfg["scoring"]
        self.pos = _phrases(PROTOTYPES_POS)
        self.neg = _phrases(PROTOTYPES_NEG)
        self.backend = self._choose_backend(sc)
        self._vec = None
        self._model = None
        if self.backend == "sbert":
            self._model = self._load_sbert(sc["sbert_model"])
        prof = sc["emb_profiles"][self.backend]
        self.slope, self.bias, self.w_emb = prof["slope"], prof["bias"], prof["w_emb"]

    @staticmethod
    def _choose_backend(sc) -> str:
        want = sc.get("embedding_backend", "auto")
        if want in ("auto", "sbert"):
            try:
                import sentence_transformers  # noqa: F401
                return "sbert"
            except Exception:
                if want == "sbert":
                    raise
                log.warning("sentence-transformers not available -> TF-IDF char n-gram fallback")
        return "tfidf"

    @staticmethod
    def _load_sbert(name):
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(name)

    def fit(self, texts: list[str]):
        allp = [p for _, p in self.pos + self.neg]
        if self.backend == "tfidf":
            from sklearn.feature_extraction.text import TfidfVectorizer
            self._vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=2)
            self._vec.fit(list(texts) + allp)
            self._P = self._vec.transform(allp)
        else:
            self._P = self._model.encode(allp, normalize_embeddings=True, show_progress_bar=False)
        self._npos = len(self.pos)
        return self

    def _sim(self, texts: list[str]) -> np.ndarray:
        if self.backend == "tfidf":
            X = self._vec.transform(texts)
            return (X @ self._P.T).toarray()
        E = self._model.encode(texts, normalize_embeddings=True, batch_size=256, show_progress_bar=False)
        return E @ self._P.T

    def score(self, texts: list[str]):
        """-> logit_emb (n,), best positive topic names, best negative topic names, max_pos, max_neg"""
        S = self._sim(texts)
        sp, sn = S[:, :self._npos], S[:, self._npos:]
        ip, in_ = sp.argmax(1), sn.argmax(1)
        mp, mn = sp.max(1), sn.max(1)
        z = mp - mn
        logit = self.slope * z + self.bias
        pos_names = np.array([self.pos[i][0] for i in ip])
        neg_names = np.array([self.neg[i][0] for i in in_])
        return logit, pos_names, neg_names, mp, mn


# ---------------------------------------------------------------------------- calibration
@dataclass
class Calibrator:
    A: float = 1.0
    B: float = 0.0
    fitted: bool = False

    def __call__(self, logit):
        return sigmoid(self.A * np.asarray(logit, dtype=float) + self.B)

    @classmethod
    def load(cls, path: str | Path) -> "Calibrator":
        p = Path(path)
        if p.exists():
            d = json.loads(p.read_text())
            return cls(A=d["A"], B=d["B"], fitted=True)
        return cls()


# ---------------------------------------------------------------------------- scorer
@dataclass
class UrlScore:
    url: str
    p: float
    logit_pre: float                 # fused logit incl. geography, before calibration
    logit_lex: float
    logit_emb: float
    p_lex: float
    p_emb: float
    geo_shift: float
    geo_note: str
    n_informative: int
    opaque: bool
    template: str
    reason: str
    pos_terms: list = field(default_factory=list)
    neg_terms: list = field(default_factory=list)
    sem_topic: str = ""

    @property
    def score(self) -> int:
        return int(round(100 * self.p))


class Scorer:
    def __init__(self, cfg: dict, calibrator: Calibrator | None = None):
        self.cfg = cfg
        sc = cfg["scoring"]
        self.tau_c, self.tau_u = sc["tau_content"], sc["tau_url"]
        self.lex = Lexicon(cfg)
        self.emb = EmbedView(cfg)
        self.we = self.emb.w_emb
        self.wl = 1.0 - self.we
        self.cal = calibrator or Calibrator()
        self.min_content_chars = cfg["crawl"]["min_text_chars"]

    def fit(self, urls: list[str]):
        parsed = [parse_url(u) for u in urls]
        self.emb.fit([p.text for p in parsed])
        return self

    # ---- URL-only ---------------------------------------------------------------------
    def score_urls(self, urls: list[str]) -> list[UrlScore]:
        parsed = [parse_url(u) for u in urls]
        ev = [self.lex.evidence_url(p) for p in parsed]
        l_emb, pos_n, neg_n, mp, mn = self.emb.score([p.text or p.domain for p in parsed])
        out = []
        for i, p in enumerate(parsed):
            L_lex = ev[i].logit
            L_emb = float(l_emb[i])
            g, gnote = geo_evidence(p, self.cfg)
            fused = (self.wl * L_lex + self.we * L_emb) / (self.wl + self.we) + g
            pr = float(self.cal(fused))
            sem = pos_n[i] if mp[i] - mn[i] > 0 else "~" + neg_n[i]
            out.append(UrlScore(
                url=p.url, p=pr, logit_pre=fused, logit_lex=L_lex, logit_emb=L_emb,
                p_lex=float(sigmoid(L_lex)), p_emb=float(sigmoid(L_emb)), geo_shift=g, geo_note=gnote,
                n_informative=p.n_informative, opaque=p.opaque, template=p.template,
                reason=self._reason_url(ev[i], gnote, p, sem, pr),
                pos_terms=[h.term for h in ev[i].pos[:3]], neg_terms=[h.term for h in ev[i].neg[:3]],
                sem_topic=str(sem),
            ))
        return out

    @staticmethod
    def _reason_url(ev, gnote, p: ParsedURL, sem: str, pr: float) -> str:
        parts = []
        if ev.pos:
            parts.append("+" + ", ".join(h.term for h in ev.pos[:3]))
        if ev.neg:
            parts.append("-" + ", ".join(h.term for h in ev.neg[:3]))
        if not ev.pos and not ev.neg:
            parts.append("no topical words in URL" + (" (opaque ID)" if p.opaque else "") + " - base rate")
        if gnote:
            parts.append(gnote)
        parts.append(f"semantic~{sem}")
        return "URL: " + "; ".join(parts)

    # ---- content ----------------------------------------------------------------------
    def score_content(self, us: UrlScore, title: str, h1: str, desc: str, body: str):
        """Re-score a crawled page.  Returns (p, logit, reason) or None if content is too thin."""
        head = " ".join(x for x in (title, h1, desc) if x)
        text = (head + " " + " ".join(body.split()[:400])).strip()
        if len(text) < self.min_content_chars:
            return None
        toks = re.findall(r"[a-z]+", text.lower())
        ev = self.lex.evidence_text(toks, min_weight=1.0)
        l_emb, pos_n, neg_n, mp, mn = self.emb.score([head if self.emb.backend == "tfidf" and head else text[:1200]])
        Lc = (self.wl * ev.logit + self.we * float(l_emb[0])) / (self.wl + self.we)
        # remove geography from the URL logit so it is applied exactly once
        Lu_nogeo = us.logit_pre - us.geo_shift
        L = (self.tau_c * Lc + self.tau_u * Lu_nogeo) / (self.tau_c + self.tau_u) + us.geo_shift
        p = float(self.cal(L))
        parts = []
        if ev.pos:
            parts.append("+" + ", ".join(h.term for h in ev.pos[:3]))
        if ev.neg:
            parts.append("-" + ", ".join(h.term for h in ev.neg[:3]))
        if not ev.pos and not ev.neg:
            parts.append("no topical terms in page text")
        if us.geo_note:
            parts.append(us.geo_note)
        title_s = (title or "")[:60]
        reason = f"Page: '{title_s}' " + "; ".join(parts) + f" (URL-only was {us.score})"
        return p, L, reason

    @staticmethod
    def disagreement(us: UrlScore) -> float:
        return abs(us.p_lex - us.p_emb)
