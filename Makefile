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

## Architecture diagrams (docs/architecture -> docs/diagrams)

LIKEC4 = npx -y likec4@1.62.0
DIAGRAM_SOURCES = docs/architecture
DIAGRAM_HASH = docs/diagrams/SOURCES.sha256

# Archify draws the flows (docs/architecture/*.sequence.json). The skill is listed in skills-lock.json and
# kept out of git; `make diagrams.tools` restores it.
SKILLS = npx -y skills@1.12.2
ARCHIFY = node .claude/skills/archify/bin/archify.mjs
SEQUENCES = $(wildcard $(DIAGRAM_SOURCES)/*.sequence.json)

.PHONY: diagrams.tools
diagrams.tools: ## Restore the Archify skill pinned in skills-lock.json
	$(SKILLS) install --frozen-lockfile --agent claude-code --copy --no-telemetry

.PHONY: diagrams
diagrams: ## Export the LikeC4 views to PNGs and the Archify sequences to SVGs in docs/diagrams
	$(LIKEC4) validate $(DIAGRAM_SOURCES)
	$(LIKEC4) export png $(DIAGRAM_SOURCES) -o docs/diagrams --flat
	@hash=$$(cat $(DIAGRAM_SOURCES)/*.c4 | shasum -a 256 | cut -d' ' -f1) && test -n "$$hash" \
		&& echo "$$hash" > $(DIAGRAM_HASH) \
		|| { echo "could not hash $(DIAGRAM_SOURCES)/*.c4; is shasum installed?"; exit 1; }
	@for f in $(SEQUENCES); do \
		name=$$(basename $$f .sequence.json); \
		$(ARCHIFY) validate sequence $$f --quality showcase --repo-root . \
			&& $(ARCHIFY) export-svg sequence $$f docs/diagrams/$$name.svg --theme light --repo-root . \
			|| exit 1; \
	done

.PHONY: diagrams.check
diagrams.check: ## Fail if a diagram source is invalid or changed since docs/diagrams was exported
	$(LIKEC4) validate $(DIAGRAM_SOURCES)
	@test "$$(cat $(DIAGRAM_SOURCES)/*.c4 | shasum -a 256 | cut -d' ' -f1)" = "$$(cat $(DIAGRAM_HASH))" \
		|| (echo "docs/architecture changed since docs/diagrams was exported; run 'make diagrams' and commit the result" && exit 1)
	@for view in $$(sed -nE 's/^[[:space:]]*view[[:space:]]+([A-Za-z0-9_]+).*/\1/p' $(DIAGRAM_SOURCES)/*.c4); do \
		test -f docs/diagrams/$$view.png \
			|| { echo "docs/diagrams/$$view.png is missing; run 'make diagrams' and commit the result"; exit 1; }; \
	done
	@tmp=$$(mktemp -d); for f in $(SEQUENCES); do \
		name=$$(basename $$f .sequence.json); \
		$(ARCHIFY) validate sequence $$f --quality showcase --repo-root . || exit 1; \
		$(ARCHIFY) export-svg sequence $$f $$tmp/$$name.svg --theme light --repo-root . > /dev/null || exit 1; \
		cmp -s $$tmp/$$name.svg docs/diagrams/$$name.svg \
			|| { echo "$$f changed since docs/diagrams/$$name.svg was exported; run 'make diagrams' and commit the result"; exit 1; }; \
	done
