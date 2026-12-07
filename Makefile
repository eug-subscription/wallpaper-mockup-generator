COMPOSE := docker compose -f docker-compose.yml -f docker-compose.local.yml

# Use the Node version pinned in .nvmrc when it's installed through nvm, so `make` works whatever
# version the terminal has active.
NODE_BIN := $(shell ls -d $(HOME)/.nvm/versions/node/v$$(cat .nvmrc).*/bin 2>/dev/null | sort -V | tail -1)
export PATH := $(if $(NODE_BIN),$(NODE_BIN):)$(PATH)

.PHONY: setup dev down logs test lint format testset list-mockups demo

.env:
	cp .env.example .env

setup: .env ## install local tools: Python packages (uv) and web packages (pnpm)
	uv sync
	cd web && pnpm install --frozen-lockfile

dev: .env ## build and start web, api, worker, redis and local postgres; waits until all are healthy
	$(COMPOSE) up --build --detach --wait
	@echo "Web: http://localhost:3000   API: http://localhost:8000/health"

down: ## stop everything (data volumes are kept)
	$(COMPOSE) down

logs: ## follow all service logs
	$(COMPOSE) logs --follow

test: ## Python tests (incl. the golden test) and web type check
	uv run pytest
	cd web && pnpm typecheck

lint:
	uv run ruff check .
	uv run ruff format --check .
	cd web && pnpm lint

format:
	uv run ruff format .
	uv run ruff check --fix .

testset:
	@echo "make testset arrives in Phase 1 (HANDOVER §10)."; exit 1

list-mockups: .env ## list the Drive mockup library and check shapes against the export sizes
	uv run python -m scripts.list_mockups

demo: ## render the reference demo (mural and pattern) into scripts/out/
	uv run python -m scripts.render_demo
