# Run summary (auto-generated)

- semantic backend: **sbert**; calibrated: False; scored_from: {'url': 19200, 'crawl': 409, 'crawl_failed': 391}

## Score distributions

| log       |   urls |   mean_score |   median |   %relevant(>=70) |   %review(40-69) |   %not(<40) |   %relevant by traffic |
|:----------|-------:|-------------:|---------:|------------------:|-----------------:|------------:|-----------------------:|
| match_log |  10000 |         83.8 |       91 |              89.5 |              3.4 |         7.1 |                   87.9 |
| miss_log  |  10000 |          7   |        2 |               0.2 |              0.5 |        99.3 |                    0.2 |

KS statistic match vs miss = **0.926** (p=0.0e+00). The match log skews high but is NOT clean - that is exactly what Task 2 audits.

## URL-only vs content score (crawled pages)

409 pages; Spearman rho = 0.46. Largest gaps (inspect and explain these in the write-up):

| url                                                                                          | outcome   |   status |   url_score |   content_score |   gap |
|:---------------------------------------------------------------------------------------------|:----------|---------:|------------:|----------------:|------:|
| countryliving.com/home-design/decorating-ideas/g2786/christmas-card-display-ideas            | ok        |      200 |          89 |               5 |    84 |
| realtor.com/living/setting-up-home/fall-closet-swap-things-to-purge-organizers               | ok        |      200 |          77 |               8 |    69 |
| homesandgardens.com/interior-design/homemade-cleaning-spray                                  | ok        |      200 |          76 |               7 |    69 |
| realtor.com/news                                                                             | ok        |      200 |          78 |              11 |    67 |
| townandcountrymag.com/style/home-decor/a69438739/best-mahjong-sets                           | ok        |      200 |          68 |               2 |    66 |
| goodhousekeeping.com/home/renovation/a74054431/best-thermostat-setting-for-heating           | ok        |      200 |          71 |               6 |    65 |
| southernliving.com/home/decor/best-bath-towels                                               | ok        |      200 |          69 |               5 |    64 |
| kiplinger.com/real-estate/real-estate-investing/1031-exchanges-and-rising-interest-rates     | ok        |      200 |          75 |              11 |    64 |
| homesandgardens.com/interior-design/bedrooms/how-to-get-rid-of-moths                         | ok        |      200 |          84 |              22 |    62 |
| goodhousekeeping.com/home/organizing/g2171/diy-closet-organizers                             | ok        |      200 |          67 |               5 |    62 |
| housebeautiful.com/design-inspiration/real-estate/g71665388/most-affordable-beach-towns-2026 | ok        |      200 |          72 |              10 |    62 |
| bostonmagazine.com/property/best-of-boston-home-2027                                         | ok        |      200 |          28 |              89 |    61 |

Crawl outcomes: {'ok': 409, 'blocked': 306, 'connection_error': 22, 'js_or_empty': 21, 'timeout': 16, 'robots_disallowed': 13, 'paywall': 11, 'robots_unreachable': 2}

## Keyword-trap regression set

36/37 pass (written by hand during development - a regression suite, NOT an unbiased estimate).

| url                                                                                       | expected   |   score | pass   |
|:------------------------------------------------------------------------------------------|:-----------|--------:|:-------|
| zillow.com/homes/for_sale/austin-tx                                                       | relevant   |      94 | True   |
| realtor.com/realestateandhomes-search/denver_co                                           | relevant   |      91 | True   |
| lennar.com/new-homes/texas/austin/floor-plans                                             | relevant   |      98 | True   |
| bankrate.com/mortgages/current-mortgage-rates                                             | relevant   |      99 | True   |
| housebeautiful.com/home-remodeling/kitchen/a1234567/kitchen-remodel-ideas                 | relevant   |      99 | True   |
| bobvila.com/articles/backyard-landscaping-ideas                                           | relevant   |      93 | True   |
| nerdwallet.com/article/mortgages/how-much-down-payment-for-a-house                        | relevant   |      96 | True   |
| thespruce.com/small-living-room-decorating-ideas-1234567                                  | relevant   |      92 | True   |
| dallasnews.com/business/real-estate/2026/11/05/dfw-home-prices-fall                       | relevant   |      88 | True   |
| hgtv.com/design/rooms/living-rooms/modern-living-room-ideas                               | relevant   |      89 | True   |
| forbes.com/advisor/mortgages/first-time-home-buyer-guide                                  | relevant   |      97 | True   |
| zillow.com/learn/how-to-sell-your-house-fast                                              | relevant   |      85 | True   |
| usnews.com/news/best-states/articles/best-places-to-live-in-the-us                        | relevant   |      77 | True   |
| barndominiumlife.com/3-bedroom-barndominium-floor-plans                                   | relevant   |      94 | True   |
| allrecipes.com/recipe/12345/homemade-apple-pie                                            | not        |       0 | True   |
| foodnetwork.com/recipes/slow-cooker-chicken-soup                                          | not        |       0 | True   |
| natashaskitchen.com/lemon-chicken-pasta                                                   | not        |       0 | True   |
| preppykitchen.com/chocolate-cake                                                          | not        |       0 | True   |
| espn.com/nfl/story/_/id/123456/home-field-advantage-playoff-race                          | not        |       0 | True   |
| si.com/mlb/home-run-derby-results                                                         | not        |       0 | True   |
| cnn.com/politics/house-of-representatives-vote-budget                                     | not        |       0 | True   |
| foxnews.com/politics/white-house-announces-new-tariffs                                    | not        |       0 | True   |
| weather.com/forecast/national/winter-storm-heads-east                                     | not        |       0 | True   |
| ign.com/articles/gta-6-release-date-trailer-breakdown                                     | not        |       0 | True   |
| people.com/celebrity/taylor-swift-travis-kelce-new-home                                   | not        |       2 | True   |
| eonline.com/news/12345/kardashian-mansion-tour                                            | not        |       1 | True   |
| wirecutter.com/gift-guides/best-gifts-for-homeowners                                      | not        |       0 | True   |
| buzzfeed.com/shopping/best-kitchen-gadgets-amazon                                         | not        |       1 | True   |
| loopnet.com/commercial-real-estate/office-space-for-lease                                 | not        |       0 | True   |
| apartments.com/austin-tx/rentals                                                          | not        |       0 | True   |
| zillow.com/rentals/austin-tx                                                              | not        |      12 | True   |
| rightmove.co.uk/property-for-sale/london.html                                             | not        |       2 | True   |
| realtor.ca/real-estate/ontario/toronto                                                    | not        |       7 | True   |
| dailymotion.com/video/x8bk2a1                                                             | not        |       4 | True   |
| nypost.com/2026/11/12/news/man-arrested-after-home-invasion-in-queens                     | not        |       2 | True   |
| yahoo.com/finance/real-estate/articles/jpmorgan-bad-news-americans-waiting-181814434.html | review     |      71 | False  |
| nypost.com/2026/11/09/real-estate/inside-ceos-38m-mansion                                 | review     |      49 | True   |

## Gold set (hand-labelled)

No `gold/gold_labels.csv` yet. Run `python -m ctfl.gold sample`, label `gold/gold_to_label.csv` by opening each page (1/0), save it as `gold/gold_labels.csv`, then `make gold-eval`.

## Recommendations

37 adds ({'page': 37}), 58 removals ({'section': 29, 'page': 21, 'site': 8}).

Score-based what-if on the observed universe (in-sample; not ground truth):

|        |   urls_matched |   volume_matched |   precision_vol |   relevant_volume_captured |   recall_vol |   irrelevant_volume_bought |
|:-------|---------------:|-----------------:|----------------:|---------------------------:|-------------:|---------------------------:|
| before |          10000 |           193125 |           0.879 |                     169817 |        0.999 |                      23308 |
| after  |           9581 |           181848 |           0.935 |                     169948 |        0.999 |                      11900 |

### Sensitivity to the business assumption p* (C/V)

|   p_star |   implied_C_over_V |   adds |   removes |   add_sampled |   remove_sampled |   after_precision_vol |   after_recall_vol |
|---------:|-------------------:|-------:|----------:|--------------:|-----------------:|----------------------:|-------------------:|
|      0.6 |               1.5  |     65 |        60 |           355 |            14818 |              0.951222 |           0.998622 |
|      0.7 |               2.33 |     37 |        58 |           192 |            14463 |              0.934561 |           0.999318 |
|      0.8 |               4    |     18 |        56 |            76 |            14136 |              0.920245 |           0.999803 |

### Top removals

| target                                        | level   |   score |   url_count |   sampled_count |
|:----------------------------------------------|:--------|--------:|------------:|----------------:|
| goodhousekeeping.com/home                     | section |      41 |         246 |            7206 |
| remax.ca                                      | site    |       5 |          51 |             689 |
| thepioneerwoman.com/home-lifestyle/gardening  | section |      26 |          26 |             628 |
| thepioneerwoman.com/home-lifestyle/crafts-diy | section |      21 |          12 |             449 |
| rightmove.co.uk                               | site    |       1 |           9 |             320 |
| jerseydigs.com                                | site    |      25 |          20 |             416 |
| cnet.com/home/smart-home                      | section |      25 |          16 |             349 |
| realtor.ca                                    | site    |       5 |          14 |             225 |
| nypost.com/2026/11/30/real-estate             | section |      22 |           5 |             263 |
| inquirer.com/real-estate                      | section |      38 |          10 |             317 |

### Top additions

| target                                                                                                                                            | level   |   score |   url_count |   sampled_count |
|:--------------------------------------------------------------------------------------------------------------------------------------------------|:--------|--------:|------------:|----------------:|
| goodhousekeeping.com/home/a70997426/riveting-vintage-photos-that-show-what-homes-used-to-look-like                                                | page    |      85 |           0 |               0 |
| inquirer.com/real-estate/housing/jules-gregory-architect-midcentury-modern-home-for-sale-lambertville-20261203.html                               | page    |      87 |           0 |               0 |
| kiplinger.com/real-estate/603612/15-us-cities-with-the-highest-average-home-prices                                                                | page    |      87 |           0 |               0 |
| thepioneerwoman.com/home-lifestyle/crafts-diy/g65581058/bathroom-paint-colors                                                                     | page    |      81 |           0 |               0 |
| townandcountrymag.com/style/home-decor/g40837219/low-light-houseplants1                                                                           | page    |      81 |           0 |               0 |
| goodhousekeeping.com/home/cleaning/a71801852/clean-greasy-kitchen-cabinets                                                                        | page    |      73 |           0 |               0 |
| goodhousekeeping.com/home/a71294584/vintage-bathroom-photos                                                                                       | page    |      96 |           0 |               0 |
| mansionglobal.com/articles/a-california-couple-remodeled-a-lakefront-home-in-texas-to-accommodate-their-10-children-and-10-grandchildren-32f259b1 | page    |      83 |           0 |               0 |
| bhg.com/kitchen/cabinets/styles/top-cabinetry-trends                                                                                              | page    |      90 |           0 |               0 |
| robbreport.com/shelter/homes-for-sale/ski-retreat-colorado-vail-mirada-1238871631                                                                 | page    |      73 |           0 |               0 |
| inquirer.com/real-estate/teen-bedroom-makeover-redesign-homes-for-sale-philadelphia-south-jersey-20261203.html                                    | page    |      92 |           0 |               0 |
| bobvila.com/lawn-and-garden/winter-plants-curb-appeal                                                                                             | page    |      81 |           0 |               0 |
| foxbusiness.com/real-estate/housing-game-rigged-real-estate-star-exposes-hidden-traps-locking-up-buyers-past-7-rates                              | page    |      90 |           0 |               0 |
| bobvila.com/lawn-and-garden/green-porch-light                                                                                                     | page    |      82 |           0 |               0 |
| bobvila.com/lawn-and-garden/yard-raking-tips                                                                                                      | page    |      76 |           0 |               0 |
