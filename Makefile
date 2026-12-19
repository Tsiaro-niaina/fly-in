BASE_PYTHON ?= python3
.DEFAULT_GOAL := install
VENV = .venv
PYTHON = $(VENV)/bin/python
STAMP = $(VENV)/.installed
MAIN = main.py
DEFAULT_MAP = maps/easy/01_linear_path.txt
ARGS ?=

.PHONY: install run gui in_window debug clean fclean lint lint-strict test

.PHONY: install-gui check
check:
	@$(BASE_PYTHON) -c 'import sys; print(sys.version); sys.exit(sys.version_info < (3, 10))'
	@for map in maps/*/*.txt; do $(BASE_PYTHON) -S main.py "$$map" >/dev/null || exit 1; done
	@echo "All bundled maps passed without third-party packages."

$(STAMP): requirements.txt Makefile
	@test -x $(PYTHON) || $(BASE_PYTHON) -m venv $(VENV)
	@$(PYTHON) -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 11) else "Use Python 3.11 for the cluster environment")'
	@$(PYTHON) -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt
	@$(PYTHON) -m pip check
	@touch $@

install-gui: install

install: $(STAMP)

run:
	@$(BASE_PYTHON) $(MAIN) $(or $(MAP),$(DEFAULT_MAP)) $(ARGS)

gui: in_window

in_window: install-gui
	@$(PYTHON) $(MAIN) $(MAP) --gui $(ARGS)

debug:
	@$(BASE_PYTHON) -m pdb $(MAIN) $(or $(MAP),$(DEFAULT_MAP)) $(ARGS)

test: $(STAMP)
	@$(PYTHON) -m pytest

clean:
	@find . -path "./.venv*" -prune -o -type d -name __pycache__ -exec rm -rf {} +
	@rm -rf .mypy_cache .pytest_cache

fclean: clean
	@rm -rf $(VENV)

lint: $(STAMP)
	@$(PYTHON) -m flake8 . --extend-exclude=$(VENV)
	@$(PYTHON) -m mypy . --exclude '(^|/)\.venv(/|$$)' \
		--warn-return-any \
		--warn-unused-ignores \
		--ignore-missing-imports \
		--disallow-untyped-defs \
		--check-untyped-defs

lint-strict: $(STAMP)
	@$(PYTHON) -m flake8 . --extend-exclude=$(VENV)
	@$(PYTHON) -m mypy . --exclude '(^|/)\.venv(/|$$)' --strict
