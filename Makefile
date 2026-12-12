PY ?= python
export PYTHONPATH := src

.PHONY: install test run crawl gold-sample gold-eval gold-fit clean
install:        ## pip install -r requirements.txt  (optional: pip install sentence-transformers)
	$(PY) -m pip install -r requirements.txt
test:
	$(PY) -m pytest -q
run:            ## score + recommend using whatever is in the crawl cache (no network)
	$(PY) -m ctfl.run
crawl:          ## fetch routed pages politely (needs internet + your email in config.yaml), then re-run everything
	$(PY) -m ctfl.run --crawl
gold-sample:    ## writes gold/gold_to_label.csv (label it by opening each page, save as gold/gold_labels.csv)
	$(PY) -m ctfl.gold sample
gold-eval:
	$(PY) -m ctfl.gold evaluate
gold-fit:       ## fit Platt calibration on the calibration half; then `make run` to apply it
	$(PY) -m ctfl.gold evaluate --fit
clean:
	rm -rf outputs/report outputs/*.csv outputs/run_metadata.json
