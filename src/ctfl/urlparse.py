"""URL -> meaningful words.

Design goals
  * split on / - _ . and glued words (wordninja), handle IDs, dates, hashes, extensions
  * keep ZONES apart: words found in the domain name are weaker evidence than words in the path
    (the 'natashaskitchen.com' keyword trap)
  * measure how much real information the URL carries (n_informative) -> drives the crawl rule
  * build a URL *template* (IDs / slugs / city_st masked) so crawling can sample representatives
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
import wordninja

_LM = getattr(getattr(wordninja, "DEFAULT_LANGUAGE_MODEL", None), "_wordcost", {})  # known English words

MULTI_SUFFIX = {
    "co.uk", "org.uk", "gov.uk", "ac.uk", "com.au", "net.au", "org.au", "co.nz", "co.in", "co.za",
    "com.br", "com.mx", "co.jp", "com.sg", "com.hk", "com.ar", "com.tr", "co.kr", "com.cn", "com.ph",
}
# Countries other than the US.  'us' and generic TLDs are NOT here.
NON_US_CCTLD = {
    "uk", "ca", "au", "nz", "ie", "in", "za", "de", "fr", "es", "it", "nl", "be", "se", "no", "dk", "fi",
    "pl", "pt", "br", "mx", "ar", "cl", "co", "jp", "kr", "cn", "hk", "sg", "ph", "my", "id", "th", "vn",
    "tr", "ru", "ua", "gr", "ch", "at", "cz", "hu", "ro", "il", "ae", "sa", "eg", "ng", "ke", "pk", "bd",
}
US_STATES = {
    "al", "ak", "az", "ar", "ca", "co", "ct", "de", "fl", "ga", "hi", "id", "il", "in", "ia", "ks", "ky", "la",
    "me", "md", "ma", "mi", "mn", "ms", "mo", "mt", "ne", "nv", "nh", "nj", "nm", "ny", "nc", "nd", "oh", "ok",
    "or", "pa", "ri", "sc", "sd", "tn", "tx", "ut", "vt", "va", "wa", "wv", "wi", "wy", "dc",
}
US_STATE_NAMES = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware", "florida",
    "georgia", "hawaii", "idaho", "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana", "maine",
    "maryland", "massachusetts", "michigan", "minnesota", "mississippi", "missouri", "montana", "nebraska",
    "nevada", "ohio", "oklahoma", "oregon", "pennsylvania", "tennessee", "texas", "utah", "vermont",
    "virginia", "washington", "wisconsin", "wyoming",
}
# Words that carry no topical information on their own.
GENERIC = {
    "www", "com", "net", "org", "html", "htm", "php", "aspx", "shtml", "amp", "article", "articles", "story",
    "stories", "news", "video", "videos", "watch", "page", "pages", "post", "posts", "entry", "index", "default",
    "content", "view", "id", "en", "us", "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are",
    "with", "your", "you", "how", "what", "why", "by", "at", "from", "it", "its", "this", "that", "be", "as",
    "feed", "rss", "tag", "tags", "category", "categories", "topic", "topics", "p", "s", "m", "t", "u", "r",
}
_SMALL = {"and", "of", "to", "in", "for", "the", "a", "at", "on", "s"}
_EXT = re.compile(r"\.(html?|php|aspx?|shtml|jsp|amp|cms)$")
_ID_PAT = re.compile(r"^[a-z]{0,3}\d{3,}[a-z0-9]*$|^[a-z]\d{2,}$")
_HEX = re.compile(r"^[0-9a-f]{12,}$")
_KEEP_ALNUM = {"401k", "1031", "3d", "2d", "4k", "3br", "2br", "4br", "5br"}


@dataclass
class ParsedURL:
    url: str
    domain: str                       # as in the URL (no scheme / www)
    registrable: str                  # e.g. 'bbc.co.uk'
    suffix: str                       # 'co.uk' / 'com'
    cctld: str | None                 # 'uk', 'ca'... only for country-code TLDs
    segments: list[str]
    domain_tokens: list[str]          # brand + subdomain words (wordninja-split)
    path_tokens: list[str]            # words in the path (in order, glued words split)
    raw_path_tokens: list[str]        # tokens before glued-word splitting (for compound matching)
    n_ids: int = 0
    n_informative: int = 0            # informative path words (known vocabulary, not generic)
    has_date: bool = False
    state_codes: list[str] = field(default_factory=list)   # from city_st patterns
    state_names: list[str] = field(default_factory=list)
    template: str = ""
    opaque: bool = False              # path is only IDs / generic words
    domain_raw: list[str] = field(default_factory=list)   # unsplit brand/subdomain labels

    @property
    def text(self) -> str:
        """Clean text used by the semantic view."""
        return " ".join(self.domain_tokens + self.path_tokens)


def split_domain(domain: str) -> tuple[str, str, str | None, list[str]]:
    """-> (registrable, suffix, cctld, subdomain labels)"""
    labels = domain.split(".")
    suffix = labels[-1]
    k = 1
    if len(labels) >= 3 and ".".join(labels[-2:]) in MULTI_SUFFIX:
        suffix = ".".join(labels[-2:])
        k = 2
    brand = labels[-(k + 1)] if len(labels) > k else labels[0]
    registrable = f"{brand}.{suffix}" if len(labels) > k else domain
    subs = labels[: -(k + 1)] if len(labels) > k + 1 else []
    tld = suffix.split(".")[-1]
    cctld = tld if tld in NON_US_CCTLD else None
    return registrable, suffix, cctld, subs


def _is_word(tok: str) -> bool:
    return len(tok) >= 3 and tok in _LM


def split_glued(tok: str) -> list[str]:
    """Split run-together words ('realestateandhomes') - only when it helps."""
    if len(tok) < 8 or not tok.isalpha() or tok in _LM:
        return [tok]
    parts = wordninja.split(tok)
    # reject over-segmentation into fragments (e.g. 'barn domini um'): every piece must be a
    # real word of >=3 letters or a tiny function word
    if any(len(p) < 3 and p not in _SMALL for p in parts):
        return [tok]
    return parts


def classify_token(tok: str) -> str:
    if not tok:
        return "empty"
    if tok in _KEEP_ALNUM:
        return "word"
    if re.fullmatch(r"(19|20)\d{2}", tok):
        return "year"
    if tok.isdigit():
        return "num" if len(tok) <= 2 else "id"
    if _HEX.match(tok):
        return "hash"
    if re.search(r"\d", tok):
        return "id" if (len(tok) >= 5 or _ID_PAT.match(tok)) else "mixed"
    if len(tok) == 1:
        return "empty"
    return "word"


def tokenize_path(segments: list[str]):
    raw_tokens, words = [], []
    n_ids, has_date = 0, False
    states, names = [], []
    for seg in segments:
        seg = _EXT.sub("", seg)
        for part in re.split(r"[-_.+~,:;=%]+", seg):
            kind = classify_token(part)
            if kind in ("id", "hash"):
                n_ids += 1
            elif kind in ("year", "num"):
                has_date = has_date or kind == "year"
            elif kind == "word":
                raw_tokens.append(part)
                words.extend(split_glued(part))
        # state evidence: 'city_st' (+ trailing zip / listing ids) - 'ca' only counts here, never alone
        for st in re.findall(r"_([a-z]{2})(?=_|$)", seg):
            if st in US_STATES:
                states.append(st)
        for w in re.split(r"[-_]", seg):
            if w in US_STATE_NAMES:
                names.append(w)
    return raw_tokens, words, n_ids, has_date, states, names


def make_template(domain: str, segments: list[str]) -> str:
    out = [domain]
    for seg in segments:
        s = _EXT.sub("", seg)
        if re.fullmatch(r"(19|20)\d{2}", s) or s.isdigit() and len(s) <= 2:
            out.append("{d}")
        elif re.fullmatch(r"[a-z0-9\-]+_[a-z]{2}(_.*)?", s) and s.split("_")[1][:2] in US_STATES:
            out.append("{city_st}")
        elif _HEX.match(s) or re.search(r"\d", s) and len(s) >= 5 and "-" not in s:
            out.append("{id}")
        elif s.count("-") >= 3:
            out.append("{slug}")
        else:
            out.append(s)
    return "/".join(out)


def parse_url(url: str) -> ParsedURL:
    u = url.strip().lower()
    parts = [p for p in u.split("/")]
    domain, segments = parts[0], [p for p in parts[1:] if p]
    registrable, suffix, cctld, subs = split_domain(domain)
    brand = registrable[: -(len(suffix) + 1)] if registrable.endswith("." + suffix) else registrable
    dom_tokens: list[str] = []
    dom_raw = [p for lab in subs + [brand] for p in lab.split("-") if p and not p.isdigit()]
    for lab in subs + [brand]:
        for piece in lab.split("-"):
            if piece and not piece.isdigit():
                dom_tokens.extend(split_glued(piece) if piece.isalpha() else [piece])
    raw, words, n_ids, has_date, states, names = tokenize_path(segments)
    informative = [w for w in words if w not in GENERIC and _is_word(w)]
    tmpl = make_template(domain, segments)
    opaque = len(informative) == 0
    return ParsedURL(
        url=u, domain=domain, registrable=registrable, suffix=suffix, cctld=cctld, segments=segments,
        domain_tokens=[t for t in dom_tokens if t not in GENERIC], domain_raw=dom_raw, path_tokens=words, raw_path_tokens=raw,
        n_ids=n_ids, n_informative=len(informative), has_date=has_date, state_codes=states,
        state_names=names, template=tmpl, opaque=opaque,
    )
