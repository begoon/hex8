default:
    @just --list

run *args:
    uv run hex8 {{args}}

test:
    uv run pytest -q

format:
    uv run ruff check --fix src tests
    uv run ruff format src tests

golden:
    bun tools/golden.ts ../rk86-js

build:
    rm -rf dist && uv build
