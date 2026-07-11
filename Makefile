.PHONY: install demo demo-gif evaluate test lint typecheck check api migrate

install:
	python3 -m pip install -e ".[dev]"

demo:
	python3 -m archproof.cli demo --format both --output-dir .artifacts/demo

demo-gif:
	python3 scripts/render_demo_gif.py --output docs/assets/demo.gif

evaluate:
	python3 scripts/evaluate.py --dataset tests/fixtures/golden/dataset.json

test:
	python3 -m pytest --cov=archproof --cov-report=term-missing

lint:
	python3 -m ruff check .
	python3 -m ruff format --check .

typecheck:
	python3 -m mypy

check: lint typecheck test evaluate

api:
	python3 -m uvicorn archproof.bootstrap:create_configured_app --factory --host 0.0.0.0 --port 8000

migrate:
	python3 -m alembic upgrade head
