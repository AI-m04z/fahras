.PHONY: build test eval serve corpus clean

build:
	python -m fahras.cli build

test:
	python -m unittest discover -s tests

eval:
	python -m fahras.cli eval

serve:
	python -m fahras.cli serve --open

corpus:
	python scripts/fetch_corpus.py

clean:
	rm -f data/index.json.gz
