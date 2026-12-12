.PHONY: check api media web e2e fixtures

check: drift api media web e2e

api media:
	uv run --locked --directory $@ ruff check .
	uv run --locked --directory $@ pytest

web:
	npm --prefix web run check

fixtures:
	uv run --locked --directory media python ../scripts/make_test_photos.py

e2e: fixtures
	npm --prefix web run e2e

.PHONY: drift
drift:
	python scripts/gp.py check
