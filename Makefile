.PHONY: test

## test   the SDK's tests (no network), in a throwaway venv
test:
	python3 -m venv .venv && .venv/bin/pip install -q -e ".[dev]" && .venv/bin/pytest -q tests
