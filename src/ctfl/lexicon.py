"""Hand-built, auditable lexicon derived from the campaign brief (the single source of truth).

Every term has a weight = its log-odds contribution to P(relevant).  Weights are judgement calls,
grouped as: strong/specific 2.5-3.5, moderate 1.5-2.4, weak 0.5-1.4.  They are NOT fitted on
model-generated pseudo-labels (avoids circularity); the gold set is used to *check* them.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field

# ----------------------------------------------------------------------------- positive topics
POS_TOPICS: dict[str, str] = {
"home_buying_selling": """
real estate|2.2 ; homes for sale|3.0 ; home for sale|3.0 ; house for sale|3.0 ; for sale|0.8 ; home buying|3.0
home buyer|3.0 ; buy a home|3.0 ; buying a home|3.0 ; buy a house|3.0 ; buying a house|3.0 ; first time buyer|2.8
first time home|2.5 ; selling your home|3.0 ; sell your home|3.0 ; selling a home|3.0 ; sell a house|3.0 ; sell my house|3.0
home seller|2.5 ; open house|2.0 ; house hunting|2.5 ; home search|2.0 ; listing|1.0 ; realtor|1.5 ; real estate agent|2.0
closing cost|2.5 ; down payment|2.5 ; home inspection|2.5 ; appraisal|1.2 ; homeowner|2.0 ; home owner|2.0
homeownership|2.5 ; home value|2.5 ; home price|2.2 ; housing|1.5 ; house|0.6 ; home|0.5 ; property|0.6
condo|1.2 ; townhome|2.0 ; townhouse|2.0 ; single family|2.5 ; home warranty|2.0 ; homeowners insurance|2.0
escrow|1.5 ; hoa|1.2 ; curb appeal|2.0 ; home staging|2.5 ; move in ready|2.0 ; first time|0.4 ; downsizing|2.5 ; downsize|2.5
empty nester|2.0 ; move up|1.0 ; real estate agent|2.0 ; broker|0.8
""",
"new_construction": """
new construction|3.2 ; new home|3.0 ; new build|2.5 ; newly built|2.5 ; homebuilder|3.0 ; home builder|3.0 ; builder|0.8
floor plan|3.0 ; model home|3.0 ; master planned|2.5 ; community|0.6 ; barndominium|2.5 ; custom home|2.8
house plan|3.0 ; home plan|3.0 ; tiny home|1.5 ; prefab|2.0 ; modular home|2.5 ; build a home|3.0 ; build a house|3.0
building a home|3.0 ; building a house|3.0 ; construction|0.8 ; move in|0.8 ; quick move in|3.0 ; spec home|3.0
""",
"mortgage_finance": """
mortgage|3.2 ; refinance|2.8 ; refi|2.0 ; home loan|3.2 ; heloc|2.5 ; home equity|2.8 ; fha|2.5 ; va loan|2.5
pre approval|2.5 ; pre approved|2.5 ; preapproval|2.5 ; interest rate|1.2 ; credit score|0.8 ; loan|0.6 ; lender|1.2
affordability|1.2 ; mortgage rate|3.2 ; closing cost|2.5 ; home affordability|2.8
""",
"housing_market": """
housing market|3.2 ; real estate market|3.2 ; home sale|2.8 ; existing home|2.5 ; housing start|3.0 ; housing inventory|3.0
case shiller|2.5 ; median home|2.5 ; housing affordability|3.0 ; housing crisis|2.5 ; housing shortage|2.5
home market|2.0 ; buyers market|2.5 ; sellers market|2.5 ; home price|2.5 ; housing data|2.5 ; home sales|2.8 ; real estate news|2.8
""",
"home_design": """
home decor|3.0 ; decor|2.0 ; decorating|3.0 ; decorate|2.2 ; decoration|1.2 ; interior design|3.0 ; interior|0.8
home design|3.0 ; design idea|1.2 ; living room|1.8 ; bedroom|1.2 ; bathroom|1.5 ; dining room|2.0 ; kitchen|1.1
kitchen remodel|3.0 ; remodel|3.0 ; remodeling|3.0 ; renovation|2.6 ; renovate|2.6 ; reno|1.5 ; makeover|2.0
home improvement|3.0 ; diy|0.8 ; paint color|3.0 ; paint|0.8 ; cabinet|1.8 ; countertop|2.2 ; flooring|2.2
backsplash|2.2 ; wallpaper|1.5 ; furniture|1.0 ; lighting|0.8 ; architecture|1.0 ; house tour|1.8 ; home tour|2.0
closet|1.5 ; mudroom|1.8 ; laundry room|2.0 ; basement|1.5 ; attic|1.0 ; garage|1.0 ; curtain|1.0 ; roof|1.2
smart home|1.8 ; bedroom idea|2.2 ; living room idea|2.5 ; bathroom idea|2.2 ; porch idea|2.5 ; patio idea|2.5 ; backyard idea|2.5 ; decor idea|3.0 ; decorating idea|3.0 ; design trend|2.0 ; home trend|2.2 ; decor trend|2.8 ; bedroom decor|2.8 ; room decor|2.8 ; christmas decor|2.6 ; kitchen design|2.8 ; kitchen idea|2.6 ; kitchen island|2.5 ; kitchen cabinet|2.8 ; kitchen trend|2.5 ; kitchen style|2.5 ; kitchen layout|2.5 ; home office|1.5 ; bathroom remodel|3.0 ; open concept|2.0 ; room design|2.2 ; home style|1.5
""",
"outdoor_living": """
landscaping|3.0 ; landscape|1.0 ; garden|0.8 ; gardening|0.8 ; patio|2.2 ; deck|1.5 ; backyard|1.8 ; outdoor living|3.0
outdoor space|2.5 ; porch|2.0 ; pool|1.0 ; fence|1.5 ; lawn|1.0 ; pergola|2.5 ; outdoor kitchen|3.0 ; yard|1.0
hardscape|2.5 ; front yard|2.5 ; garden design|2.8 ; outdoor|0.5
""",
"relocation_neighborhood": """
relocation|2.0 ; relocate|2.0 ; moving to|1.5 ; best places to live|2.8 ; cost of living|1.5 ; neighborhood|1.0
neighbourhood|1.0 ; suburb|1.2 ; school district|1.0 ; city guide|1.0 ; living in|0.8 ; best place to live|2.8
where to live|2.2 ; moving guide|2.0
""",
}

# Terms that count as an explicit BUY / SELL cue (discounts the rentals-only penalty).
BUY_CUES = {"for sale", "buy", "buying", "buyer", "mortgage", "new home", "new construction", "homes for sale",
            "home for sale", "house for sale", "sell", "selling", "home buying", "first time buyer", "home buyer"}

# ----------------------------------------------------------------------------- negative topics
NEG_TOPICS: dict[str, str] = {
"food": """
recipe|4.0 ; cooking|3.0 ; cook|1.5 ; bake|2.5 ; baking|3.0 ; cookie|3.0 ; cake|3.0 ; dessert|3.0 ; dinner|2.5
lunch|2.0 ; breakfast|2.5 ; chicken|2.5 ; pasta|2.5 ; soup|2.5 ; salad|2.5 ; casserole|3.0 ; air fryer|3.0
instant pot|3.0 ; slow cooker|3.0 ; sourdough|3.0 ; cheesecake|3.0 ; brownie|3.0 ; pancake|3.0 ; pie|2.0
cocktail|2.5 ; meal prep|3.0 ; vegan|2.0 ; food|1.5 ; restaurant|2.0 ; cuisine|2.5 ; sauce|2.0 ; snack|2.0
chocolate|2.0 ; bread|2.0 ; cheese|2.0 ; lasagna|3.0 ; pizza|2.5 ; taco|2.5 ; steak|2.5 ; salmon|2.5 ; shrimp|2.5
cinnamon|2.0 ; pumpkin|1.2 ; muffin|3.0 ; frosting|3.0 ; roast|1.0 ; grill|1.0 ; seasoning|2.0 ; ingredient|2.0
""",
"gifts_shopping": """
gift|3.0 ; gift guide|3.5 ; deal|1.2 ; black friday|3.0 ; cyber monday|3.0 ; coupon|2.5 ; roundup|3.0 ; shopping|2.5
on sale|2.5 ; discount|2.0 ; stocking stuffer|3.0 ; wishlist|2.5 ; best sellers|2.5 ; amazon|1.5 ; prime day|3.0
""",
"celebrity_entertainment": """
celebrity|3.0 ; celeb|3.0 ; kardashian|3.0 ; taylor swift|3.0 ; movie|2.5 ; film|2.0 ; tv|1.0 ; netflix|2.5
hollywood|2.5 ; actor|2.5 ; actress|2.5 ; singer|2.5 ; album|2.5 ; concert|2.5 ; oscars|3.0 ; grammys|3.0 ; emmy|3.0
trailer|2.5 ; episode|2.5 ; bachelor|2.5 ; reality tv|3.0 ; horoscope|3.0 ; entertainment|2.5 ; gossip|3.0
meghan|3.0 ; markle|3.0 ; prince harry|3.0 ; royal|1.5 ; dating|2.0 ; relationship|1.5 ; zodiac|2.5 ; viral|1.5
""",
"sports": """
nfl|3.5 ; nba|3.5 ; mlb|3.5 ; nhl|3.5 ; mls|3.0 ; wnba|3.5 ; ncaa|3.0 ; soccer|3.0 ; football|3.0 ; basketball|3.0
baseball|3.0 ; hockey|3.0 ; cricket|3.0 ; tennis|2.0 ; golf|2.0 ; wwe|3.5 ; ufc|3.5 ; mma|3.0 ; espn|3.0 ; playoff|3.0
super bowl|3.5 ; world series|3.5 ; touchdown|3.0 ; quarterback|3.0 ; score|1.5 ; sport|3.5 ; league|1.5 ; lockout|2.0
home run|3.5 ; nascar|3.0 ; formula 1|3.0 ; premier league|3.5 ; athlete|2.5 ; coach|1.0 ; heisman|3.0 ; rotation|0.8
""",
"gaming": """
gaming|3.5 ; gamer|3.0 ; esports|3.5 ; playstation|3.5 ; xbox|3.5 ; nintendo|3.5 ; gta|3.5 ; fortnite|3.5
minecraft|3.5 ; elden ring|3.5 ; pokemon|3.5 ; walkthrough|2.5 ; game|1.5 ; steam|0.8 ; boss|1.0 ; wiki|1.0 ; quiz|2.5 ; trivia|2.5
""",
"politics_crime_news": """
trump|3.0 ; biden|3.0 ; election|3.0 ; senate|3.0 ; congress|3.0 ; democrat|3.0 ; republican|3.0 ; politic|3.5
white house|3.0 ; government shutdown|3.0 ; tariff|2.0 ; war|2.5 ; ukraine|3.0 ; gaza|3.0 ; israel|2.5 ; russia|2.5
military|2.5 ; missile|2.5 ; immigration|2.5 ; crime|3.5 ; murder|3.5 ; arrested|3.0 ; arrest|3.0 ; police|3.0
shooting|3.0 ; killed|3.0 ; dead|2.5 ; death|2.5 ; obituary|3.5 ; obituaries|3.5 ; lawsuit|2.0 ; charged|2.5
charge|1.5 ; theft|3.0 ; fraud|2.5 ; trial|2.5 ; court|1.5 ; sheriff|3.0 ; investigation|2.0 ; house of representatives|3.0
wanted|1.0 ; suspect|3.0 ; prison|3.0 ; sentenced|3.0 ; fire|1.0 ; crash|2.0 ; breaking|1.5
""",
"weather": """
weather|3.5 ; forecast|3.0 ; hurricane|3.0 ; tornado|3.0 ; storm|2.5 ; snow|1.5 ; temperature|2.0 ; rain|1.5
blizzard|3.0 ; heat wave|3.0 ; flood|2.0
""",
"commercial_realestate": """
commercial real estate|4.0 ; commercial|1.5 ; office space|3.0 ; industrial|2.0 ; warehouse|2.0 ; retail space|3.0
cre|2.0 ; coworking|2.5 ; office building|3.0 ; multifamily investing|2.5 ; shopping center|2.5
""",
"rentals_only": """
rent|2.0 ; rental|2.5 ; for rent|3.0 ; to rent|3.0 ; lease|2.0 ; tenant|2.0 ; landlord|2.0 ; apartment|1.2
airbnb|2.5 ; vacation rental|3.0 ; renting|2.5 ; renter|2.5 ; sublet|3.0
""",
"other_offtopic": """
stock|1.5 ; crypto|2.0 ; bitcoin|2.5 ; earnings|1.5 ; wall street|2.0 ; fashion|2.0 ; beauty|2.0 ; makeup|2.5
skincare|2.5 ; puzzle|1.5 ; car|1.0 ; suv|1.5 ; pet|1.2 ; dog|1.2 ; cat|1.0 ; baby|1.0 ; wedding|1.5 ; hotel|1.5
vacation|1.5 ; travel|1.0 ; craft|1.5 ; napkin|1.5 ; party|1.0 ; halloween|1.0 ; thanksgiving|0.8 ; hanukkah|1.5
cleaning|0.8 ; accused|2.5 ; best|0.5 ; tested|1.0 ; gadget|2.0 ; coffee maker|2.0 ; review|0.7 ; buying guide|1.5 ; found dead|3.0 ; body|1.0 ; fruit fly|1.0 ; health|0.8 ; diet|2.0 ; workout|2.0 ; horror|2.0 ; anime|3.0 ; podcast|1.5
""",
}

# ----------------------------------------------------------------------------- domain-only cues
# Curated brand knowledge (external prior knowledge, NOT learned from the logs).
BRANDS_POS: dict[str, float] = {
    "realtor": 2.5, "zillow": 3.0, "redfin": 3.0, "trulia": 3.0, "movoto": 3.0, "remax": 3.0,
    "coldwell banker": 3.0, "lennar": 3.5, "pulte": 3.5, "dr horton": 3.5, "toll brothers": 3.5, "kb home": 3.5,
    "nahb": 3.0, "housebeautiful": 1.0, "house beautiful": 1.0, "homes and gardens": 1.0, "houzz": 3.0,
    "hgtv": 1.2, "the spruce": 1.0, "family handyman": 2.5, "bob vila": 3.0, "this old house": 3.0,
    "old house": 2.0, "curbed": 2.5, "elle decor": 1.0, "dwell": 2.0, "livability": 2.5, "fannie mae": 2.5,
    "freddie mac": 2.5, "bhg": 1.0, "better homes": 1.0, "mortgage": 3.0, "realty": 2.5, "realestate": 2.5,
    "real estate": 2.5, "housing": 1.5, "homebuilder": 3.0, "newhomesource": 3.5, "architectural digest": 1.5,
    "century 21": 2.5, "bankrate": 1.0, "homelight": 2.5, "opendoor": 2.5, "compass": 0.5,
}
BRANDS_POS_EXACT: dict[str, float] = {"homes.com": 3.0, "newhomeguide.com": 3.5, "houses.com": 2.5}
BRANDS_NEG: dict[str, float] = {
    "loopnet": 4.0, "apartments": 3.0, "rent": 2.5, "zumper": 3.0, "airbnb": 3.0, "espn": 3.0, "ign": 3.0,
    "buzzfeed": 1.5, "yahoo": 0.0, "allrecipes": 3.5, "delish": 3.5, "epicurious": 3.5, "foodnetwork": 3.5,
    "taboola": 2.0, "dailymotion": 2.0, "weather": 3.5, "kitchen": 1.5, "recipes": 3.5, "eats": 2.5, "chef": 2.5,
    "bake": 2.5, "baker": 2.5, "cook": 2.0, "cooking": 3.0, "food": 2.5, "foodie": 3.0, "sports": 3.5, "sport": 3.0,
    "gaming": 3.0, "games": 3.0, "game": 2.5, "gamer": 3.0, "fandom": 3.0, "wiki": 1.0, "celeb": 3.0, "gossip": 3.0,
    "obituaries": 3.0, "tmz": 3.5, "people": 1.0, "collider": 3.0, "pushsquare": 3.5, "sofascore": 3.5, "vice": 1.0,
}

# glued compounds looked for as substrings of single raw tokens -> canonical lexicon term (for dedupe)
COMPOUNDS_POS: dict[str, tuple[str, float, str]] = {
    "realestate": ("real estate", 2.2, "home_buying_selling"), "newhome": ("new home", 3.0, "new_construction"),
    "homesforsale": ("homes for sale", 3.0, "home_buying_selling"), "floorplan": ("floor plan", 3.0, "new_construction"),
    "barndominium": ("barndominium", 2.5, "new_construction"), "townhome": ("townhome", 2.0, "home_buying_selling"),
    "townhouse": ("townhouse", 2.0, "home_buying_selling"), "homebuyer": ("home buyer", 3.0, "home_buying_selling"),
    "homeowner": ("homeowner", 2.0, "home_buying_selling"), "homeimprovement": ("home improvement", 3.0, "home_design"),
    "mortgage": ("mortgage", 3.2, "mortgage_finance"), "renovation": ("renovation", 3.0, "home_design"),
    "remodel": ("remodel", 3.0, "home_design"), "homedecor": ("home decor", 3.0, "home_design"),
    "interiordesign": ("interior design", 3.0, "home_design"), "newconstruction": ("new construction", 3.2, "new_construction"),
    "homebuilder": ("homebuilder", 3.0, "new_construction"), "landscaping": ("landscaping", 3.0, "outdoor_living"),
    "refinanc": ("refinance", 2.8, "mortgage_finance"), "homeloan": ("home loan", 3.2, "mortgage_finance"),
    "newhomecommunit": ("new home", 3.0, "new_construction"), "housingmarket": ("housing market", 3.2, "housing_market"),
}
COMPOUNDS_NEG: dict[str, tuple[str, float, str]] = {
    "recipe": ("recipe", 4.0, "food"), "dessert": ("dessert", 3.0, "food"), "football": ("football", 3.0, "sports"),
    "basketball": ("basketball", 3.0, "sports"), "baseball": ("baseball", 3.0, "sports"),
    "playstation": ("playstation", 3.5, "gaming"), "celebrity": ("celebrity", 3.0, "celebrity_entertainment"),
    "horoscope": ("horoscope", 3.0, "celebrity_entertainment"), "obituar": ("obituary", 3.5, "politics_crime_news"),
    "politic": ("politic", 3.5, "politics_crime_news"), "weather": ("weather", 3.5, "weather"),
    "commercialrealestate": ("commercial real estate", 4.0, "commercial_realestate"),
}

# ----------------------------------------------------------------------------- semantic prototypes
PROTOTYPES_POS = {
    "buying_selling": "buying a home, first-time home buyer guide, selling your house, homes for sale listings, real estate agent, closing costs, down payment, open house",
    "new_construction": "new construction homes, new home communities, floor plans, homebuilder, townhomes, single family house plans, model homes",
    "mortgage": "mortgage rates, home loan, refinance, pre-approval, FHA loan, home equity, mortgage lenders",
    "market_news": "housing market trends, home prices, home sales, real estate market news, local housing inventory, housing affordability",
    "home_design": "home decor ideas, interior design, living room, bedroom, bathroom design, kitchen remodel, home renovation, paint colors, cabinets, flooring",
    "outdoor_living": "landscaping, backyard, patio, outdoor living, garden design, deck, lawn, porch ideas",
    "relocation": "moving to a new city, relocation guide, best places to live, neighborhood guide, cost of living, suburbs, school districts",
}
PROTOTYPES_NEG = {
    "food": "recipes, cooking, baking, dinner ideas, desserts, cookies, meal prep, food blog",
    "gifts": "gift guide, holiday gift ideas, best deals, shopping roundup, black friday deals, coupons",
    "celebrity": "celebrity news, entertainment gossip, movies and tv shows, royal family, hollywood actors, music artists",
    "sports": "sports scores, nfl nba mlb nhl soccer football basketball baseball games, playoffs, athletes, wwe ufc",
    "gaming": "video games, gaming news, playstation xbox nintendo, walkthrough guides, esports",
    "politics_crime": "politics election congress president, crime police arrests shootings, court trial, obituaries, war and military news",
    "weather": "weather forecast, hurricane storm snow temperatures",
    "commercial_rentals": "commercial real estate, office space, rental listings, apartments for rent, tenants and landlords",
    "other": "stock market, cryptocurrency, health, travel, fashion, beauty, cars, pets, quizzes",
}

_NO_STEM = {"news", "series", "gas", "bus", "focus", "campus", "lens", "this", "his", "its", "us", "as", "is", "was",
            "has", "plus", "canvas", "analysis", "basis", "gps", "ios", "yes", "bonus", "boss", "pass", "dress", "mess",
            "success", "address", "express", "access", "class", "glass", "grass", "chess", "mass", "loss", "cross",
            "ceiling", "its", "always", "perhaps", "kansas", "texas", "arkansas", "illinois", "arizonas", "paris"}


def stem(t: str) -> str:
    if t in _NO_STEM or len(t) <= 3:
        return t
    if t.endswith("ies") and len(t) > 4:
        return t[:-3] + "y"
    if t.endswith("s") and not t.endswith(("ss", "us", "is")):
        return t[:-1]
    return t


def _parse_block(block: str):
    for item in re.split(r"[;\n]+", block):
        item = item.strip()
        if not item:
            continue
        term, w = item.rsplit("|", 1)
        yield tuple(stem(x) for x in term.strip().split()), float(w), term.strip()


@dataclass
class Hit:
    term: str
    weight: float
    topic: str
    polarity: int          # +1 relevant, -1 irrelevant
    zone: str              # 'd' domain | 'p' path | 'c' content
    eff: float = 0.0       # effective weight after zone multiplier


@dataclass
class Evidence:
    pos: list[Hit] = field(default_factory=list)
    neg: list[Hit] = field(default_factory=list)
    P: float = 0.0
    N: float = 0.0
    logit: float = 0.0
    buy_cue: bool = False


class Lexicon:
    def __init__(self, cfg: dict):
        sc = cfg["scoring"]
        self.gamma, self.neg_w = sc["gamma"], sc["neg_weight"]
        self.zone_mult, self.prior = sc["domain_zone_mult"], sc["prior_logit"]
        self.rental_disc = sc["rental_buy_discount"]
        self.pos, self.neg = {}, {}
        for topic, blk in POS_TOPICS.items():
            for toks, w, raw in _parse_block(blk):
                if toks not in self.pos or self.pos[toks][0] < w:
                    self.pos[toks] = (w, topic, raw)
        for topic, blk in NEG_TOPICS.items():
            for toks, w, raw in _parse_block(blk):
                if toks not in self.neg or self.neg[toks][0] < w:
                    self.neg[toks] = (w, topic, raw)
        self.brand_pos = {tuple(stem(x) for x in k.split()): v for k, v in BRANDS_POS.items()}
        self.brand_neg = {tuple(stem(x) for x in k.split()): v for k, v in BRANDS_NEG.items() if v > 0}
        self.maxn = max(len(k) for d in (self.pos, self.neg, self.brand_pos, self.brand_neg) for k in d)

    # -- scanning ------------------------------------------------------------------------
    def _scan(self, tokens: list[str], zone: str, hits: dict, brands: bool):
        toks = [stem(t) for t in tokens]
        i = 0
        while i < len(toks):
            matched = False
            for n in range(min(self.maxn, len(toks) - i), 0, -1):
                key = tuple(toks[i:i + n])
                found = False
                if brands and zone == "d":
                    if key in self.brand_pos:
                        self._add(hits, " ".join(key), self.brand_pos[key], "brand", +1, zone, mult=1.0)
                        found = True
                    if key in self.brand_neg:
                        self._add(hits, " ".join(key), self.brand_neg[key], "domain_cue", -1, zone, mult=1.0)
                        found = True
                    if found:
                        i += n; matched = True; break
                if key in self.pos:
                    w, topic, raw = self.pos[key]
                    self._add(hits, raw, w, topic, +1, zone)
                    found = True
                if key in self.neg:
                    w, topic, raw = self.neg[key]
                    self._add(hits, raw, w, topic, -1, zone)
                    found = True
                if found:
                    i += n; matched = True; break
            if not matched:
                i += 1

    def _add(self, hits, term, w, topic, pol, zone, mult=None):
        m = mult if mult is not None else (self.zone_mult if zone == "d" else 1.0)
        key = (term, pol)
        eff = w * m
        if key not in hits or hits[key].eff < eff:
            hits[key] = Hit(term, w, topic, pol, zone, eff)

    def _compounds(self, raw_tokens: list[str], zone: str, hits: dict):
        for rt in raw_tokens:
            if len(rt) < 8:
                continue
            for sub, (term, w, topic) in COMPOUNDS_POS.items():
                if sub in rt:
                    self._add(hits, term, w, topic, +1, zone)
            for sub, (term, w, topic) in COMPOUNDS_NEG.items():
                if sub in rt:
                    self._add(hits, term, w, topic, -1, zone)

    # -- public --------------------------------------------------------------------------
    def evidence_url(self, p) -> Evidence:
        hits: dict = {}
        self._scan(p.domain_tokens, "d", hits, brands=True)
        self._scan(p.domain_raw, "d", hits, brands=True)
        if p.registrable in BRANDS_POS_EXACT:
            self._add(hits, p.registrable, BRANDS_POS_EXACT[p.registrable], "brand", +1, "d", mult=1.0)
        self._compounds(p.domain_raw, "d", hits)
        self._scan(p.path_tokens, "p", hits, brands=False)
        self._compounds(p.raw_path_tokens, "p", hits)
        return self._combine(list(hits.values()))

    def evidence_text(self, tokens: list[str], min_weight: float = 1.0) -> Evidence:
        hits: dict = {}
        self._scan(tokens, "c", hits, brands=False)
        self._compounds(tokens, "c", hits)
        hs = [h for h in hits.values() if h.weight >= min_weight]
        return self._combine(hs)

    def _combine(self, hits: list[Hit]) -> Evidence:
        ev = Evidence()
        ev.buy_cue = any(h.polarity > 0 and (h.term in BUY_CUES) for h in hits)
        for h in hits:
            if h.polarity < 0 and h.topic == "rentals_only" and ev.buy_cue:
                h.eff *= self.rental_disc
            (ev.pos if h.polarity > 0 else ev.neg).append(h)
        ev.pos.sort(key=lambda h: -h.eff)
        ev.neg.sort(key=lambda h: -h.eff)
        ev.P = sum(self.gamma ** j * h.eff for j, h in enumerate(ev.pos))
        ev.N = self.neg_w * sum(self.gamma ** j * h.eff for j, h in enumerate(ev.neg))
        ev.logit = self.prior + ev.P - ev.N
        return ev


# ----------------------------------------------------------------------------- geography
HARD_NON_US = {"rightmove.co.uk", "zoopla.co.uk", "onthemarket.com", "realtor.ca", "remax.ca", "centris.ca",
               "domain.com.au", "realestate.com.au", "99acres.com", "magicbricks.com", "idealista.com",
               "seloger.com", "immobiliare.it", "propertyguru.com.sg", "daft.ie", "zillow.ca", "kijiji.ca",
               "royallepage.ca", "point2homes.ca"}
LOCALE_SEGMENTS = {"uk", "en-gb", "gb", "en-au", "au", "en-ca", "fr-ca", "canada", "international", "global",
                   "ireland", "india", "australia", "england", "scotland", "wales", "en-in", "en-nz"}
US_CUE_WORDS = {"usa", "american", "america", "fha", "irs", "401k", "hoa", "zillow", "realtor"}


def geo_evidence(p, cfg: dict) -> tuple[float, str]:
    """Geography as EVIDENCE (logit shift), hard only on strong evidence.  Returns (shift, note)."""
    sc = cfg["scoring"]
    us_cue = bool(p.state_codes or p.state_names or (set(p.path_tokens) & US_CUE_WORDS))
    if p.registrable in HARD_NON_US:
        return sc["geo_hard"], f"non-US portal ({p.registrable})"
    if p.cctld:
        if us_cue:
            return sc["geo_cctld_with_us_cue"], f".{p.cctld} domain but US cue in path"
        return sc["geo_cctld"], f"non-US domain (.{p.cctld})"
    locs = [s for s in p.segments if s in LOCALE_SEGMENTS]
    if locs:
        if us_cue:
            return sc["geo_cctld_with_us_cue"], f"locale '/{locs[0]}' but US cue in path"
        return sc["geo_cctld"] + 0.5, f"non-US locale '/{locs[0]}'"
    if p.state_codes or p.state_names:
        return sc["geo_us_cue"], "US place in URL"
    return 0.0, ""
