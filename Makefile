.PHONY: help install sync test lint format typecheck run clean

# Default target showing help instructions
help:
	@echo "Vibecheck Development Targets:"
	@echo "  make install    - Sync dependencies using uv"
	@echo "  make test       - Run tests using pytest"
	@echo "  make lint       - Run ruff check and format checks"
	@echo "  make format     - Format source and test files using ruff"
	@echo "  make typecheck  - Run strict type checking using mypy"
	@echo "  make run        - Launch the app in a development environment"
	@echo "  make clean      - Clean cache and virtual environment directories"

install:
	uv sync --all-extras

sync: install

test:
	QT_QPA_PLATFORM=offscreen PYTHONPATH=src uv run pytest

lint:
	uv run ruff check src/ tests/
	uv run ruff format src/ tests/ --check

format:
	uv run ruff format src/ tests/

typecheck:
	uv run mypy src/ tests/

run:
	PYTHONPATH=src uv run python -m vibecheck

clean:
	rm -rf .venv .mypy_cache .pytest_cache .ruff_cache htmlcov
	find . -type d -name "__pycache__" -exec rm -r {} +
