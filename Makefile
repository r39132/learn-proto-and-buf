# ─── Makefile ──────────────────────────────────────────────────────────────────
# BookStore gRPC service — common development tasks.
#
# Prerequisites:
#   pyenv   — python version management  (https://github.com/pyenv/pyenv)
#   uv      — python package / venv tool  (https://github.com/astral-sh/uv)
#   buf     — protobuf toolchain          (https://buf.build/docs/cli/installation/)
#
# Quick start:
#   make setup          # Install deps (first-time setup)
#   make generate-local # Generate Python stubs from proto files
#   make test           # Run all tests
#   make server         # Start the gRPC server (Ctrl-C to stop)
#   make client         # Run the demo client (server must be running)
# ───────────────────────────────────────────────────────────────────────────────

.PHONY: all setup install generate generate-local lint lint-proto format \
        format-proto breaking test server client clean help

# Python path so both src/ and gen/python/ are importable as one namespace package.
PYTHONPATH := $(CURDIR)/src:$(CURDIR)/gen/python

# ── Default ─────────────────────────────────────────────────────────────────

all: help

# ── Setup ────────────────────────────────────────────────────────────────────

## setup: Install all dependencies (runtime + dev) via uv.
setup:
	uv sync --all-groups

## install: Alias for setup.
install: setup

# ── Code generation ──────────────────────────────────────────────────────────

## generate: Generate Python stubs using buf (remote plugins — requires internet).
##           buf.gen.yaml uses BSR remote plugins; no local protoc toolchain needed.
generate:
	buf generate
	@echo "✓ buf generate complete (remote plugins)"

## generate-local: Generate Python stubs using grpcio-tools (offline / fallback).
##                 Produces identical output to 'make generate' without BSR.
generate-local:
	@echo "→ Generating Python protobuf stubs with grpcio-tools…"
	rm -rf gen/python/bookstore
	mkdir -p gen/python/bookstore/v1
	PYTHONPATH=$(PYTHONPATH) uv run python -m grpc_tools.protoc \
		-I./proto \
		--python_out=gen/python \
		--grpc_python_out=gen/python \
		--pyi_out=gen/python \
		proto/bookstore/v1/bookstore.proto
	@echo "✓ Generation complete — files written to gen/python/"

# ── Linting & Formatting ─────────────────────────────────────────────────────

## lint: Lint Python source code with ruff.
lint:
	uv run ruff check src/ tests/

## lint-proto: Lint proto files with buf (checks naming conventions, style, etc.).
lint-proto:
	buf lint
	@echo "✓ buf lint passed"

## format: Auto-format Python source code with ruff.
format:
	uv run ruff format src/ tests/

## format-proto: Auto-format proto files with buf.
format-proto:
	buf format -w
	@echo "✓ buf format complete"

## type-check: Run mypy static type analysis.
type-check:
	uv run mypy src/ --ignore-missing-imports

# ── Breaking-change detection ────────────────────────────────────────────────

## breaking: Detect breaking proto changes against the main branch.
##           Run this in CI before merging schema changes.
breaking:
	buf breaking --against '.git#branch=main'

# ── Tests ─────────────────────────────────────────────────────────────────────

## test: Run the full test suite.
test:
	PYTHONPATH=$(PYTHONPATH) uv run pytest tests/ -v

## test-watch: Re-run tests on file changes (requires pytest-watch: uv add --dev pytest-watch).
test-watch:
	PYTHONPATH=$(PYTHONPATH) uv run ptw tests/ src/ -- -v

# ── Run ───────────────────────────────────────────────────────────────────────

## server: Start the gRPC server on port 50051.
server:
	PYTHONPATH=$(PYTHONPATH) uv run python -m bookstore.server

## client: Run the demo client (server must already be running).
client:
	PYTHONPATH=$(PYTHONPATH) uv run python -m bookstore.client

# ── Buf workflow demos ────────────────────────────────────────────────────────

## buf-lint: Show buf linting output (same as lint-proto, just more explicit name).
buf-lint:
	buf lint --error-format=text

## buf-build: Compile proto files into a buf image (FileDescriptorSet).
buf-build:
	buf build -o /dev/null
	@echo "✓ Proto files compile cleanly"

## buf-info: Show information about the buf workspace modules.
buf-info:
	buf config ls-modules

# ── Cleanup ───────────────────────────────────────────────────────────────────

## clean: Remove generated artifacts and Python caches.
clean:
	rm -rf gen/python/bookstore
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .mypy_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .ruff_cache -exec rm -rf {} + 2>/dev/null || true
	@echo "✓ Cleaned"

## clean-all: Remove generated artifacts, caches, and the virtual environment.
clean-all: clean
	rm -rf .venv
	@echo "✓ Also removed .venv"

# ── Help ──────────────────────────────────────────────────────────────────────

## help: List available make targets with descriptions.
help:
	@echo ""
	@echo "  BookStore gRPC — Makefile targets"
	@echo "  ─────────────────────────────────"
	@grep -E '^## ' $(MAKEFILE_LIST) | sed 's/## /  /'
	@echo ""
