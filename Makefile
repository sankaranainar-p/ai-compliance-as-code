PYTHON ?= python3

.PHONY: install test verify

install:
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -r requirements-lock.txt

test:
	$(PYTHON) -m pytest

verify:
	$(PYTHON) -m pytest
	$(PYTHON) paper/verify_from_paper.py
	$(PYTHON) -m harness.validate_paper
