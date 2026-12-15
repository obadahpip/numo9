# Numo9 developer commands.  Requires Docker with Compose v2 and GNU Make.

COMPOSE_DEV := docker compose -f docker-compose.dev.yml
WAIT_TIMEOUT ?= 900

PYTHON ?= python
MAKEMESSAGES := python manage.py makemessages -l en_CA -l fr_CA --no-location --no-wrap

.PHONY: mobile-metadata help up down restart ps logs build clean images i18n i18n-check docs docs-serve seed-companion-apps perf-directory perf-dashboard perf-search perf-reports perf-invoices perf-org-dashboard perf-assurance perf-sku-rankings perf-movement-analysis perf-kpi-dashboard perf-scale scale-fixture fixtures-phase1

help: ## List available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-10s %s\n", $$1, $$2}'

up: ## Build and start the dev stack; waits until every service is healthy
	$(COMPOSE_DEV) up -d --build --wait --wait-timeout $(WAIT_TIMEOUT)
	$(COMPOSE_DEV) ps

down: ## Stop the dev stack (keeps data volumes)
	$(COMPOSE_DEV) down

restart: down up ## Restart the dev stack

ps: ## Show dev stack service status
	$(COMPOSE_DEV) ps

logs: ## Follow dev stack logs
	$(COMPOSE_DEV) logs -f --tail=100

build: ## Build dev images without starting
	$(COMPOSE_DEV) build

clean: ## Stop the dev stack and remove its data volumes
	$(COMPOSE_DEV) down -v

images: ## Build production (runtime) images for backend and frontend
	docker build --target runtime -t numo9-backend:local backend
	docker build -f frontend/Dockerfile --target runtime -t numo9-frontend:local .

i18n: ## Regenerate catalogues: FormatJS extract (+ add missing keys) and Django makemessages (dev stack)
	pnpm --filter @numo9/frontend run i18n:extract
	$(PYTHON) backend/tools/check_i18n.py frontend --extracted frontend/.i18n/extracted.json --write
	$(COMPOSE_DEV) exec -T backend $(MAKEMESSAGES)
	$(PYTHON) backend/tools/compile_messages.py

i18n-check: ## Run the frontend i18n lint, missing-key check and glossary lint locally
	pnpm --filter @numo9/frontend run lint:i18n
	pnpm --filter @numo9/frontend run i18n:extract
	$(PYTHON) backend/tools/check_i18n.py frontend --extracted frontend/.i18n/extracted.json
	$(PYTHON) backend/tools/check_glossary.py

docs: ## Build the documentation site (strict) into site/
	$(PYTHON) -m mkdocs build --strict

docs-serve: ## Preview the documentation site on http://127.0.0.1:8001
	$(PYTHON) -m mkdocs serve --dev-addr 127.0.0.1:8001

# Store listings as code (Y-04-T12). DRY_RUN=1 (default): Fastlane validates against App Store
# Connect and Play Console without changing them; DRY_RUN=0 publishes; DRY_RUN=local never
# contacts a console (no credentials needed). Credentials: see mobile/store/README.md.
DRY_RUN ?= 1
mobile-metadata: ## Store listings EN/FR: build + check limits, then Fastlane upload (DRY_RUN=1 validate, 0 publish, local offline)
	$(PYTHON) mobile/store/build_metadata.py
	$(PYTHON) mobile/store/build_metadata.py --check --report
ifeq ($(DRY_RUN),local)
	@echo "mobile-metadata: local dry run, consoles not contacted"
else
	cd mobile/store && DRY_RUN=$(DRY_RUN) fastlane ios metadata
	cd mobile/store && DRY_RUN=$(DRY_RUN) fastlane android metadata
endif

seed-companion-apps: ## Register Numo9 Bank, Receipts and Commerce (planned) in the app registry (W-02-T25; idempotent)
	$(COMPOSE_DEV) exec -T backend python manage.py seed_companion_apps

perf-directory: ## k6: organisation directory p95 < 300 ms over 2,000 orgs (V-01-T07; needs k6)
	$(COMPOSE_DEV) exec -T backend python manage.py seed_practice --orgs 2000 --password "$${SEED_PASSWORD:?set SEED_PASSWORD}"
	k6 run -e BASE_URL=$${BASE_URL:-http://127.0.0.1:8000} -e PASSWORD="$$SEED_PASSWORD" tools/perf/k6/directory-search.js

perf-dashboard: ## k6: practice home p95 < 1.5 s over 2,000 orgs (V-04-T10; needs k6)
	$(COMPOSE_DEV) exec -T backend python manage.py seed_practice --orgs 2000 --password "$${SEED_PASSWORD:?set SEED_PASSWORD}"
	k6 run -e BASE_URL=$${BASE_URL:-http://127.0.0.1:8000} -e PASSWORD="$$SEED_PASSWORD" tools/perf/k6/practice-dashboard.js

perf-search: ## k6: search p95 < 150 ms over 1,000,000 documents (A-09-T10; needs k6)
	$(COMPOSE_DEV) exec -T backend python manage.py seed_search --docs 1000000 --password "$${SEED_PASSWORD:?set SEED_PASSWORD}"
	k6 run -e BASE_URL=$${BASE_URL:-http://127.0.0.1:8000} -e PASSWORD="$$SEED_PASSWORD" tools/perf/k6/search.js

perf-reports: ## k6: report runs p95 < 3 s over a 100,000-line ledger (K-01-T17; needs k6)
	$(COMPOSE_DEV) exec -T backend python manage.py seed_report_books --lines 100000 --password "$${SEED_PASSWORD:?set SEED_PASSWORD}"
	k6 run -e BASE_URL=$${BASE_URL:-http://127.0.0.1:8000} -e PASSWORD="$$SEED_PASSWORD" tools/perf/k6/reports.js

perf-invoices: ## k6: invoices list and sales overview p95 < 1 s over 10,000 invoices (D-09-T11; needs k6)
	$(COMPOSE_DEV) exec -T backend python manage.py seed_sales_list --invoices 10000 --password "$${SEED_PASSWORD:?set SEED_PASSWORD}"
	k6 run -e BASE_URL=$${BASE_URL:-http://127.0.0.1:8000} -e PASSWORD="$$SEED_PASSWORD" tools/perf/k6/invoices-list.js

perf-org-dashboard: ## Organisation home < 1.5 s on the fixture org: pytest budget + k6 p95 (K-05-T10; k6 part needs k6)
	cd backend && $(PYTHON) -m pytest -q -p no:cacheprovider tests/test_org_dashboard_performance.py
	$(COMPOSE_DEV) exec -T backend python manage.py seed_report_books --lines 100000 --password "$${SEED_PASSWORD:?set SEED_PASSWORD}"
	k6 run -e BASE_URL=$${BASE_URL:-http://127.0.0.1:8000} -e PASSWORD="$$SEED_PASSWORD" tools/perf/k6/org-dashboard.js

perf-assurance: ## Nightly assurance run timed on 500 fixture orgs, must fit 60 min (K-09-T26; scratch DB)
	$(COMPOSE_DEV) exec -T -e NUMO9_ALLOW_FIXTURES=1 backend python manage.py make_fixture_practice --orgs 500 --lines 500 --scratch
	@echo "First night (every finding created), two report workers:"
	$(COMPOSE_DEV) exec -T backend python manage.py assurance_timing --prefix Fixture --target-orgs 500 --workers 2 --window-minutes 60 --check
	@echo "Steady state (findings refreshed), one report worker:"
	$(COMPOSE_DEV) exec -T backend python manage.py assurance_timing --prefix Fixture --target-orgs 500 --workers 1 --window-minutes 60 --check

perf-sku-rankings: ## k6: best-sellers rankings p95 < 1.5 s over 500 SKUs × 2 years × 100,000 lines (H-09-T12; needs k6)
	$(COMPOSE_DEV) exec -T backend python manage.py seed_sales_facts --lines 100000 --password "$${SEED_PASSWORD:?set SEED_PASSWORD}"
	k6 run -e BASE_URL=$${BASE_URL:-http://127.0.0.1:8000} -e PASSWORD="$$SEED_PASSWORD" tools/perf/k6/sku-rankings.js

perf-movement-analysis: ## k6: movement & cover p95 < 1.5 s over 800 item × location pairs, 100k lines + movements, 320k snapshots (H-10-T11; needs k6)
	$(COMPOSE_DEV) exec -T backend python manage.py seed_sales_facts --lines 100000 --password "$${SEED_PASSWORD:?set SEED_PASSWORD}"
	$(COMPOSE_DEV) exec -T backend python manage.py seed_stock_movements
	k6 run -e BASE_URL=$${BASE_URL:-http://127.0.0.1:8000} -e PASSWORD="$$SEED_PASSWORD" tools/perf/k6/movement-analysis.js

perf-kpi-dashboard: ## k6: KPI grid p95 < 1.5 s on the analytics seed (100k lines, 320k snapshots) with its ledger (H-13-T13; needs k6)
	$(COMPOSE_DEV) exec -T backend python manage.py seed_sales_facts --lines 100000 --password "$${SEED_PASSWORD:?set SEED_PASSWORD}"
	$(COMPOSE_DEV) exec -T backend python manage.py seed_stock_movements
	$(COMPOSE_DEV) exec -T backend python manage.py seed_kpi_books
	k6 run -e BASE_URL=$${BASE_URL:-http://127.0.0.1:8000} -e PASSWORD="$$SEED_PASSWORD" tools/perf/k6/kpi-dashboard.js

perf-scale: ## S-05-T11: k6 scale scenarios (reports, directory, dashboards, 50 users per org) on the scale fixture; needs k6
	BASE_URL=$${BASE_URL:-http://127.0.0.1:8000} PASSWORD="$${SEED_PASSWORD:?set SEED_PASSWORD}" tests/perf/run-scale.sh

scale-fixture: ## S-05-T10: 500 organisations × 100,000 journal lines (+ tax codes, bank lines, documents) on a staging-sized scratch DB
	$(COMPOSE_DEV) exec -T -e NUMO9_ALLOW_FIXTURES=1 backend python manage.py make_scale_practice --orgs $${ORGS:-500} --lines $${LINES:-100000} --scratch --password "$${SEED_PASSWORD:?set SEED_PASSWORD}"

fixtures-phase1: ## Load the Phase 1 fixtures: REFINED's teardown journals + negative-cash scenarios (C-03-T16)
	$(COMPOSE_DEV) exec -T backend python manage.py load_phase1_fixtures
