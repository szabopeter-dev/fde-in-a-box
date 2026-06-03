.PHONY: ingest demo eval test clean

ingest:   ## build the SQLite db from the messy CSV exports
	python3 -m fdebox.cli ingest

demo:     ## answer a handful of sample questions
	python3 -m fdebox.cli demo

eval:     ## run the eval harness (exits non-zero below the quality gate)
	python3 -m fdebox.cli eval

test:     ## run unit + eval tests
	python3 -m unittest discover -t . -s tests -v

clean:
	rm -f fdebox.db eval/RESULTS.md
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
