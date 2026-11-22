.PHONY: help install demo test lint up down logs doctor

help:
	@echo "make install   install into .venv"
	@echo "make demo      run the offline demo (mock Flagsmith + dashboard) on :8000"
	@echo "make test      run the test suite"
	@echo "make up        start self-hosted Flagsmith + Whistle + shop (needs .env)"
	@echo "make down      stop the stack"
	@echo "make doctor    check the Flagsmith connection and warehouse"
	@echo "make logs      follow the Whistle container logs"

install:
	python3 -m venv .venv
	./.venv/bin/pip install -q --upgrade pip
	./.venv/bin/pip install -q -e ".[dev,demo]"

demo:
	./.venv/bin/python -m whistle.cli demo --host 0.0.0.0 --port 8000

test:
	./.venv/bin/python -m pytest

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f whistle

doctor:
	./.venv/bin/python -m whistle.cli doctor
