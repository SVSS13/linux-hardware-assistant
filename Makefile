SHELL := /usr/bin/env bash
PYTHON := $(shell if [ -x /usr/bin/python3.13 ]; then echo /usr/bin/python3.13; elif command -v python3.13 >/dev/null 2>&1; then command -v python3.13; else command -v python3; fi)
VENV := .venv
VENV_PY := $(VENV)/bin/python
VENV_PIP := $(VENV)/bin/pip
VENV_PYTEST := $(VENV)/bin/pytest
HWA_WEB_PORT ?= 8765

.PHONY: setup test test-live eval eval-quick heldout eval-heldout chat doctor privacy-scan api web

setup:
	$(PYTHON) -m venv $(VENV)
	$(VENV_PIP) install --upgrade pip
	$(VENV_PIP) install -r requirements.txt

test:
	$(VENV_PYTEST)

test-live:
	$(VENV_PYTEST) -m live

eval:
	$(VENV_PY) scripts/eval.py --resume

eval-quick:
	$(VENV_PY) scripts/eval.py --quick

heldout:
	$(VENV_PY) scripts/heldout.py

eval-heldout:
	$(VENV_PY) scripts/eval_heldout.py

chat:
	$(VENV_PY) -m hwassistant.cli chat

doctor:
	$(VENV_PY) -m hwassistant.cli doctor

privacy-scan:
	$(VENV_PY) scripts/privacy_scan.py

api:
	$(VENV_PY) -m uvicorn hwassistant.web.api:app --host 127.0.0.1 --port $(HWA_WEB_PORT)

web:
	npm --prefix frontend run dev -- --host 127.0.0.1
