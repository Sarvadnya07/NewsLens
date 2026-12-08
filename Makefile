# ==============================================================================
# NewsLens India — Developer Automation Makefile
# ==============================================================================

.PHONY: help dev test build up down logs backup restore smoke clean

help:
	@echo "NewsLens India Development and Release Targets:"
	@echo "  make dev       - Start local development backend & frontend"
	@echo "  make test      - Run all backend and frontend unit tests"
	@echo "  make build     - Build production frontend bundle"
	@echo "  make up        - Start production containers via docker compose"
	@echo "  make down      - Stop production containers"
	@echo "  make logs      - Tail container logs"
	@echo "  make backup    - Execute online SQLite backup"
	@echo "  make restore   - Restore database from backup archive (FILE=<path>)"
	@echo "  make smoke     - Run post-deployment smoke tests"
	@echo "  make clean     - Remove ephemeral build artifacts and caches"

test:
	pytest tests/ -q
	cd frontend && pnpm test && pnpm run lint

build:
	cd frontend && pnpm run build

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f

backup:
	python scripts/backup_db.py

restore:
	python scripts/restore_db.py $(FILE)

smoke:
	python scripts/smoke_test.py

clean:
	rm -rf .pytest_cache .ruff_cache frontend/dist frontend/node_modules/.vite
