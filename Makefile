# Recipes Manager Recommender Makefile
# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

# ============================================================================
# Configuration
# ============================================================================
.PHONY: help install test lint build clean docker

# ============================================================================
# Help
# ============================================================================
help: ## Show this help message
	@echo "Recipes Manager Recommender - Makefile"
	@echo ""
	@echo "Available targets:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""

# ============================================================================
# Installation
# ============================================================================

install: install-deps install-editable ## Install all dependencies

install-deps: ## Install runtime dependencies
	pip install -r requirements.txt

install-dev: install-deps install-test ## Install development dependencies
	pip install -e ".[dev]"

install-test: ## Install test dependencies
	pip install -r requirements-test.txt

install-editable: ## Install package in editable mode
	pip install -e .

# ============================================================================
# Development
# ============================================================================

run: ## Run the development server
	PYTHONPATH=src FLASK_ENV=development FLASK_DEBUG=true flask --app recipes_recommender.app:app run --host 0.0.0.0 --port 5000 --debug

run-prod: ## Run in production mode
	PYTHONPATH=src FLASK_ENV=production flask --app recipes_recommender.app:app run --host 0.0.0.0 --port 5000

shell: ## Open a Python shell with app context
	@PYTHONPATH=src python -c "from recipes_recommender.app import create_app; app = create_app(); app.app_context().push(); import code; code.interact(local={'app': app})"

# ============================================================================
# Testing
# ============================================================================

test: ## Run all tests
	PYTHONPATH=src python -m pytest tests/ -v

test-unit: ## Run unit tests
	PYTHONPATH=src python -m pytest tests/unit/ -v

test-integration: ## Run integration tests
	PYTHONPATH=src python -m pytest tests/integration/ -v

test-cov: ## Run tests with coverage
	PYTHONPATH=src python -m pytest tests/ --cov=src/recipes_recommender --cov-report=term-missing

test-cov-html: ## Run tests with HTML coverage report
	PYTHONPATH=src python -m pytest tests/ --cov=src/recipes_recommender --cov-report=html

# ============================================================================
# Linting & Formatting
# ============================================================================

lint: lint-black lint-isort lint-flake8 lint-mypy ## Run all linters

lint-black: ## Run black formatter
	PYTHONPATH=src python -m black src/recipes_recommender tests/ --check

lint-isort: ## Run isort formatter
	PYTHONPATH=src python -m isort src/recipes_recommender tests/ --check-only

lint-flake8: ## Run flake8 linter
	PYTHONPATH=src python -m flake8 src/recipes_recommender tests/ --count --select=E9,F63,F7,F82 --show-source --statistics

lint-mypy: ## Run mypy type checker
	PYTHONPATH=src python -m mypy src/recipes_recommender

lint-bandit: ## Run bandit security linter
	PYTHONPATH=src python -m bandit -r src/recipes_recommender

lint-safety: ## Run safety security checker
	python -m safety check -r requirements.txt

format: format-black format-isort ## Format code

format-black: ## Format code with black
	PYTHONPATH=src python -m black src/recipes_recommender tests/

format-isort: ## Format imports with isort
	PYTHONPATH=src python -m isort src/recipes_recommender tests/

# ============================================================================
# Build
# ============================================================================

build: compile-requirements ## Build the project

compile-requirements: ## Compile requirements.txt from requirements.in
	pip-compile requirements.in

build-docker: ## Build Docker image
	docker build -t recipes-manager-recommender:latest .

build-docker-dev: ## Build Docker image for development
	docker build -t recipes-manager-recommender:dev --target builder .

# ============================================================================
# Clean
# ============================================================================

clean: clean-python clean-test clean-build ## Clean all build artifacts

clean-python: ## Clean Python artifacts
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	find . -type f -name "*.pyo" -delete 2>/dev/null || true

clean-test: ## Clean test artifacts
	rm -rf .coverage coverage.xml htmlcov/ .pytest_cache/

clean-build: ## Clean build artifacts
	rm -rf build/ dist/ *.egg-info/
	rm -rf .mypy_cache/ .dmypy.json

# ============================================================================
# Docker
# ============================================================================

docker-build: build-docker ## Build Docker image (alias)

docker-run: ## Run Docker container
	docker run -p 5000:5000 --name recipes-recommender recipes-manager-recommender:latest

docker-run-dev: ## Run Docker container in development mode
	docker run -p 5000:5000 -v $(shell pwd):/app --name recipes-recommender-dev recipes-manager-recommender:latest

docker-stop: ## Stop Docker container
	docker stop recipes-recommender || true
	docker stop recipes-recommender-dev || true

docker-rm: ## Remove Docker container
	docker rm recipes-recommender || true
	docker rm recipes-recommender-dev || true

docker-clean: docker-stop docker-rm ## Clean Docker containers

# ============================================================================
# Documentation
# ============================================================================

docs: ## Generate documentation (placeholder)
	@echo "Documentation generation not yet implemented"

# ============================================================================
# CI/CD
# ============================================================================

ci: test lint ## Run CI checks (tests + linting)

ci-full: test-cov lint-safety lint-bandit ## Run full CI checks
