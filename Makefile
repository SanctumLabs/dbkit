# define standard colors
ifneq (,$(findstring xterm,${TERM}))
	BLACK        := $(shell tput -Txterm setaf 0)
	RED          := $(shell tput -Txterm setaf 1)
	GREEN        := $(shell tput -Txterm setaf 2)
	YELLOW       := $(shell tput -Txterm setaf 3)
	LIGHTPURPLE  := $(shell tput -Txterm setaf 4)
	PURPLE       := $(shell tput -Txterm setaf 5)
	BLUE         := $(shell tput -Txterm setaf 6)
	WHITE        := $(shell tput -Txterm setaf 7)
	RESET := $(shell tput -Txterm sgr0)
else
	BLACK        := ""
	RED          := ""
	GREEN        := ""
	YELLOW       := ""
	LIGHTPURPLE  := ""
	PURPLE       := ""
	BLUE         := ""
	WHITE        := ""
	RESET        := ""
endif

.PHONY: help
help: ## describe all commands
	@grep -E '^[a-zA-Z_]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-30s\033[0m %s\n", $$1, $$2}'

.PHONY: default
default: build

install: ## Installs dependencies
	poetry install

.PHONY: run-examples
run-examples: ## Runs the usage examples in docs/ against PostgreSQL (DATABASE_URL, ASYNC_DATABASE_URL)
	poetry run python docs/sql/usage.py
	poetry run python docs/sql/async_usage.py

.PHONY: test
test: ## Runs tests
	poetry run pytest -vv -s -o log_cli=true -o log_cli_level=DEBUG -o cache_dir=/tmp tests/$(test)

.PHONY: test-cover
test-cover: ## Runs tests with coverage
	poetry run coverage run --source='./sanctumlabs_dbkit/' -m pytest -v --junitxml junit-report.xml tests/ && poetry run coverage xml && poetry run coverage report -m

.PHONY: format
format: ## Formats files and applies safe lint fixes with ruff (rewrites files)
	poetry run ruff check --fix .
	poetry run ruff format .

.PHONY: lint-mypy
lint-mypy: ## runs type checker with mypy
	poetry run mypy .

.PHONY: lint-ruff
lint-ruff: ## Checks lint rules and formatting with ruff, without changing files
	poetry run ruff check .
	poetry run ruff format --check .

.PHONY: lint-ty
lint-ty: ## Runs type checking with ty
	poetry run ty check

.PHONY: lint
lint: lint-ruff lint-mypy lint-ty ## Runs every check without changing files

.PHONY: clean
clean: ## removes dist folder
	rm -rf dist

.PHONY: build
build: ## builds project; set VERSION=vX.Y.Z to override the version derived from git tags
	poetry self add "poetry-dynamic-versioning[plugin]"
	poetry dynamic-versioning enable
	$(if $(VERSION),POETRY_DYNAMIC_VERSIONING_BYPASS=$(patsubst v%,%,$(VERSION)) )poetry build

.PHONY: publish-gitlab
publish-gitlab: build ## publish python package to Gitlab package registry
	TWINE_PASSWORD=${CI_JOB_TOKEN} TWINE_USERNAME=gitlab-ci-token poetry run twine upload --repository-url ${CI_API_V4_URL}/projects/${CI_PROJECT_ID}/packages/pypi dist/*

.PHONY: publish-pypi
publish-pypi: build ## publish python package to PyPI
	poetry run twine upload --verbose --skip-existing -u '__token__' dist/*
