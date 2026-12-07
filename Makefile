.PHONY: up down logs test lint fmt dashboard demo-down demo-up

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f api

test:
	cd services/api && python -m pytest -q

lint:
	ruff check --config services/api/pyproject.toml services
	ruff format --check --config services/api/pyproject.toml services

fmt:
	ruff format --config services/api/pyproject.toml services

dashboard:
	python scripts/gen_dashboard.py

demo-down:
	curl -s -X POST "localhost:8001/admin/down?on=true"

demo-up:
	curl -s -X POST "localhost:8001/admin/down?on=false"

.PHONY: sky-up sky-down sky-test sky-dashboard

SKY = docker compose -f docker-compose.yml -f skybridge/docker-compose.skybridge.yml

sky-up:
	$(SKY) up -d --build

sky-down:
	$(SKY) down

sky-test:
	cd skybridge/collector && python -m pytest -q && cd ../gateway && python -m pytest -q

sky-dashboard:
	python skybridge/scripts/gen_dashboard.py
