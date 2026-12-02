# SwingDesk — one command to set up, one to run.
#   make setup     create venv, install backend + frontend, build UI, create .env
#   make run       start the platform at http://127.0.0.1:8000 (demo mode works with no keys)
#   make test      full test suite
#   make research  download data, run the full validation pipeline, train the confidence model
#   make kill      engage the kill switch from the command line (make unkill to release)

PY ?= python3
VENV := .venv
BIN := $(VENV)/bin
PORT ?= 8000

.PHONY: setup run test research data confidence ui dev kill unkill status clean-demo

setup: $(BIN)/swingdesk frontend/dist/index.html .env
	@mkdir -p var
	@echo ""
	@echo "Setup complete. Start with: make run   (then open http://127.0.0.1:$(PORT))"

$(BIN)/swingdesk: backend/pyproject.toml
	@$(PY) -c 'import sys; assert sys.version_info >= (3, 11), "Python 3.11+ required"'
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -q --upgrade pip
	$(BIN)/pip install -q -e "backend[dev]"
	@touch $(BIN)/swingdesk

frontend/node_modules: frontend/package.json
	cd frontend && npm install --no-audit --no-fund
	@touch frontend/node_modules

frontend/dist/index.html: frontend/node_modules $(shell find frontend/src -type f 2>/dev/null) frontend/index.html
	cd frontend && npx vite build

ui: frontend/dist/index.html

.env:
	cp .env.example .env

run: setup
	$(BIN)/swingdesk serve --port $(PORT)

dev:
	( $(BIN)/swingdesk serve --port $(PORT) & ) ; cd frontend && npx vite

test: $(BIN)/swingdesk
	cd backend && ../$(BIN)/python -m pytest -q

data: $(BIN)/swingdesk
	$(BIN)/swingdesk data --refresh

research: $(BIN)/swingdesk
	$(BIN)/swingdesk data
	$(BIN)/swingdesk research
	$(BIN)/swingdesk confidence

confidence: $(BIN)/swingdesk
	$(BIN)/swingdesk confidence

kill:
	$(BIN)/swingdesk kill

unkill:
	$(BIN)/swingdesk unkill

status:
	$(BIN)/swingdesk status

clean-demo:
	rm -f var/demo.db var/demo.db-wal var/demo.db-shm
