# Cognify — one-command helpers.  Run `make help` to list them.
PY      := $(CURDIR)/.venv/bin/python
LOGS    := .run
BE_PORT := 8000
FE_PORT := 5173

.DEFAULT_GOAL := help
.PHONY: help setup run stop restart status logs backend frontend test test-backend lint build check clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'

setup: ## Create .venv and install backend + frontend dependencies
	@test -d .venv || python3 -m venv .venv
	.venv/bin/pip install -q -r requirements.txt pytest pytest-asyncio httpx
	cd frontend && npm install --no-audit --no-fund
	@test -f backend/.env || echo "NOTE: backend/.env is missing - copy backend/.env.example (if present) and fill it in."

run: ## Start backend (8000) and frontend (5173) in the background
	@mkdir -p $(LOGS)
	@lsof -ti tcp:$(BE_PORT) -sTCP:LISTEN >/dev/null 2>&1 && echo "backend already running" || \
		(cd backend && nohup $(PY) -m uvicorn main:app --port $(BE_PORT) > ../$(LOGS)/backend.log 2>&1 < /dev/null &)
	@lsof -ti tcp:$(FE_PORT) -sTCP:LISTEN >/dev/null 2>&1 && echo "frontend already running" || \
		(cd frontend && nohup npx vite --port $(FE_PORT) > ../$(LOGS)/frontend.log 2>&1 < /dev/null &)
	@sleep 6
	@$(MAKE) --no-print-directory status

stop: ## Stop backend and frontend
	@for p in $(BE_PORT) $(FE_PORT); do pids=$$(lsof -ti tcp:$$p -sTCP:LISTEN); [ -n "$$pids" ] && kill $$pids && echo "stopped :$$p" || echo ":$$p not running"; done

restart: stop run ## Stop, then start again

status: ## Show whether the servers are up
	@curl -s -o /dev/null -w "backend  :$(BE_PORT)  /health -> %{http_code}\n" localhost:$(BE_PORT)/health || echo "backend  :$(BE_PORT)  down"
	@curl -s -o /dev/null -w "frontend :$(FE_PORT)  -> %{http_code}\n" localhost:$(FE_PORT) || echo "frontend :$(FE_PORT)  down"

logs: ## Follow both server logs (Ctrl+C to quit)
	tail -n 30 -f $(LOGS)/backend.log $(LOGS)/frontend.log

backend: ## Run the backend in the foreground (auto-reload)
	cd backend && $(PY) -m uvicorn main:app --reload --port $(BE_PORT)

frontend: ## Run the frontend in the foreground
	cd frontend && npm run dev -- --port $(FE_PORT)

test: test-backend ## Run all tests

test-backend: ## Backend tests on the in-memory store (never touches a real database)
	cd backend && MONGODB_URI="" $(PY) -m pytest -q --deselect test_mongo_connection.py::test_connection

lint: ## ESLint on the frontend
	cd frontend && npx eslint .

build: ## Production build of the frontend
	cd frontend && npx vite build

check: test build ## What CI runs: backend tests + frontend build

clean: ## Remove logs and the frontend build output
	rm -rf $(LOGS) frontend/dist
