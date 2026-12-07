.PHONY: setup dev dev-mock test lint typecheck build verify clean

PYTHON ?= python
VENV_PY ?= backend/.venv/bin/python

setup:
	cd backend && $(PYTHON) -m venv .venv
	$(VENV_PY) -m pip install --upgrade pip
	$(VENV_PY) -m pip install -e "backend[dev]"
	npm --prefix desktop-hud ci

dev:
	powershell -ExecutionPolicy Bypass -File scripts/dev.ps1

dev-mock:
	powershell -ExecutionPolicy Bypass -File scripts/dev.ps1 -Provider mock

test:
	$(VENV_PY) -m pytest backend/tests -v

lint:
	$(VENV_PY) -m ruff check backend/src backend/tests

typecheck:
	npm --prefix desktop-hud run typecheck

build:
	npm --prefix desktop-hud run build

verify: lint test typecheck build

clean:
	rm -rf backend/.pytest_cache backend/.ruff_cache backend/htmlcov desktop-hud/dist desktop-hud/dist-electron desktop-hud/release
