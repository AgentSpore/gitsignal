.PHONY: install dev run smoke docker

install:
	uv sync

dev:
	uv run uvicorn gitsignal.main:app --host 0.0.0.0 --port 8896 --reload

run:
	uv run uvicorn gitsignal.main:app --host 0.0.0.0 --port 8896

smoke:
	uv run python smoke_test.py

docker:
	docker build -t gitsignal:local .
	docker run --rm -p 8896:8896 --env-file .env gitsignal:local
