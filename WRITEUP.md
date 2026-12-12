# Contextual Targeting Feedback Loop

## 1. Scoring (Task 1)
Each URL receives `round(100 * P(relevant))`. The score fuses lexical and semantic logits, then adds geography evidence:
`logit = (w_lex * L_lex + w_emb * L_emb) / (w_lex + w_emb) + G`.

- **Parsing:** split URL components, segment glued words, separate domain and path evidence, and ignore dates, IDs and file extensions.
- **Lexical:** `L_lex = prior + P - N`; evidence decays by `gamma = 0.6`, negatives are weighted `1.3`, and the prior is `-1.5`.
- **Semantic:** SBERT (`all-MiniLM-L6-v2`) compares URL text with positive and negative topic prototypes. TF-IDF is the fallback.
- **Geography:** US cues, locale paths and country domains adjust the score; strong non-US signals can exclude a page.

Bands are relevant `>=70`, review `40-69`, and not relevant `<40`. The configured bid threshold `p*=0.70` and review floor `0.40` are business assumptions, not facts from the brief. Fusion weights are hand-set; pseudo-labels are not used to train the scorer.

## 2. Crawl
The router ranks ambiguous, low-information, disagreeing and high-traffic template examples by value of information; the crawl budget is 800 pages, capped at four per template. The final run attempted 800 pages: **409 ok, 306 blocked, 22 connection errors, 21 JS/empty, 16 timeouts, 13 robots-disallowed, 11 paywalls and 2 robots-unreachable**. Robots rules, a descriptive contact UA, per-domain rate limits and SQLite caching are used.

Successful content changed 409 scores; 391 failures retain URL-only scores and are marked `crawl_failed`. The other 19,200 URLs were not selected and remain URL-only. Failed crawls cannot support additions.

## 3. Validation
- **Distributions:** SBERT match mean 83.8 (89.5% score `>=70`; 87.9% by sampled traffic); miss mean 7.0 (0.2% score `>=70`). Match/miss KS = **0.926**. The match set is not clean.
- **Traps:** 36/37 pass. The miss is a Yahoo housing article expected in review but scored 71. This hand-written set is a regression check, not an unbiased test.
- **URL vs. content:** 409 successful pages; Spearman rho = **0.46**. Country Living's Christmas-card display page fell from 89 to 5 because its content is seasonal craft/shopping, not property intent. Conversely, Boston Magazine's “Best of Boston Home” rose from 28 to 89, but the fetched text contains an anti-scraper challenge; that score is unreliable and exposes an extraction limitation.
- **Gold labels (preliminary):** 119 of 200 URLs were labeled from retrieved page content; 81 are blank because pages were blocked, unavailable or prohibited from scraping. These are **assistant judgments, not independent human gold labels**, so the metrics below are exploratory and need human verification. The labeled set has 60 calibration / 59 evaluation URLs and 36% relevant prevalence. Evaluation: ROC-AUC **0.854**, Brier **0.164**.

| Evaluation threshold | Precision | Recall | F0.5 |
|---|---:|---:|---:|
| Configured `p*=0.70` | 0.769 | 0.588 | 0.725 |
| Review floor `0.40` | 0.438 | 0.824 | 0.483 |
| Best calibration F0.5 threshold `0.60` | 0.636 | 0.824 | 0.667 |

Reliability (predicted vs. observed relevance): `0-0.2` (n=25, 0.092 vs 0.080); `0.2-0.4` (n=2, 0.320 vs 0.500); `0.4-0.6` (n=12, 0.507 vs 0.083); `0.6-0.8` (n=16, 0.708 vs 0.562); `0.8-1.0` (n=4, 0.862 vs 1.000). The small, incomplete, assistant-labeled sample is not sufficient to tune the model or claim validated performance.

## 4. Recommendations (Tasks 2-3)
Both logs enter a path trie. A dynamic program selects the utility-maximizing entries; additions must also pass Wilson lower-bound gates, and recommendations are the diff from the current list. On the final scores: **58 removals** (8 sites, 29 sections, 21 pages) and **37 additions, all pages**. The largest removal is `goodhousekeeping.com/home` (246 URLs; 27% score relevant), illustrating why broad sections can need narrower entries.

On the observed sample, the score-based simulation raises volume-weighted precision from **87.9% to 93.5%**, reduces irrelevant volume from **23.3k to 11.9k**, and preserves relevant volume (169.8k to 169.9k). This is in-sample, score-based—not ground truth. Sensitivity at `p*=0.6/0.7/0.8` gives 65/37/18 additions and 60/58/56 removals; additions are threshold-sensitive.

## 5. Operating safeguards
Keep changes human-approved initially; require buyer sign-off for site-level changes and high-volume removals. Re-audit on a schedule, refresh independently labeled gold data, monitor drift, and never feed recommendations back into scoring. Page-level adds use `p>=0.70`; section/site adds require at least 7/12 URLs and Wilson lower bounds of 0.70/0.80. Failed crawls keep their URL score and cannot justify an add.
