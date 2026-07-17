# learn-proto-and-buf

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.13-blue?logo=python&logoColor=white)](https://www.python.org/)
[![gRPC](https://img.shields.io/badge/gRPC-enabled-brightgreen?logo=grpc)](https://grpc.io/)
[![buf](https://img.shields.io/badge/buf-enabled-6C67F5?logo=data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI+PHBhdGggZmlsbD0id2hpdGUiIGQ9Ik0xMiAyTDIgN2wxMCA1IDEwLTV6TTIgMTdsOSA1IDktNVY3bC05IDV6Ii8+PC9zdmc+)](https://buf.build/)
[![Tests](https://img.shields.io/badge/tests-20%20passing-brightgreen?logo=pytest)](tests/)
[![Code style: ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

A hands-on Python project for learning **proto3**, **buf**, and **gRPC** together.

Implements a `BookstoreService` — a realistic CRUD + streaming gRPC service — using Python best practices: **pyenv** for interpreter pinning, **uv** for fast dependency management, **ruff** + **mypy** for quality, and **pytest** for testing.

---

## What you'll learn

| Topic | Where |
|---|---|
| Proto3 syntax — messages, enums, maps, optional, repeated, streaming | `proto/bookstore/v1/bookstore.proto` |
| buf workspace & lint configuration | `buf.yaml` |
| buf code generation with BSR remote plugins | `buf.gen.yaml` |
| Offline code generation with `grpcio-tools` | `make generate-local` |
| Implementing a gRPC server in Python | `src/bookstore/server.py` |
| Consuming a gRPC service from a Python client | `src/bookstore/client.py` |
| Testing gRPC services with a real server | `tests/test_server.py` |
| Detecting breaking proto changes in CI | `make breaking` |

---

## Prerequisites

| Tool | Install | Purpose |
|---|---|---|
| **pyenv** | [github.com/pyenv/pyenv](https://github.com/pyenv/pyenv) | Python version management |
| **uv** | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | Fast package & venv manager |
| **buf** | [buf.build/docs/cli/installation](https://buf.build/docs/cli/installation/) | Protobuf toolchain |

---

## Quick start

```bash
# 1. Install Python 3.13.3 (pyenv reads .python-version automatically)
pyenv install 3.13.3

# 2. Install all dependencies (runtime + dev) into a local .venv
make setup               # or: uv sync --all-groups

# 3. Generate Python stubs from the proto file
make generate-local      # offline, uses grpcio-tools
# make generate          # online, uses buf BSR remote plugins

# 4. Run the test suite
make test                # 20 tests — all should pass

# 5. Start the server (terminal 1)
make server              # listens on :50051

# 6. Run the demo client (terminal 2)
make client
```

---

## Project structure

```
learn-proto-and-buf/
├── .python-version              ← pyenv: pins Python 3.13.3
├── pyproject.toml               ← uv project: deps, ruff, mypy, pytest config
├── uv.lock                      ← reproducible lock file
├── Makefile                     ← common dev tasks
├── buf.yaml                     ← buf workspace: lint + breaking rules
├── buf.gen.yaml                 ← buf codegen: BSR remote plugins
│
├── proto/
│   └── bookstore/
│       └── v1/
│           └── bookstore.proto  ← proto3 schema (messages, enums, service)
│
├── gen/python/                  ← AUTO-GENERATED — never edit by hand
│   └── bookstore/
│       └── v1/
│           ├── bookstore_pb2.py      ← message classes
│           ├── bookstore_pb2_grpc.py ← Stub + Servicer base classes
│           └── bookstore_pb2.pyi     ← type stubs for mypy / IDE
│
├── src/
│   └── bookstore/               ← namespace package (no __init__.py)
│       ├── server.py            ← gRPC server + BookstoreServicer
│       └── client.py            ← demo client
│
├── tests/
│   └── test_server.py           ← 20 pytest tests
│
└── docs/
    ├── architecture.md          ← system architecture + technology choices
    ├── dataflow.md              ← data flow diagrams + protobuf wire format
    └── sequence.md              ← per-RPC sequence diagrams
```

---

## Proto3 schema highlights

```protobuf
// Streaming RPC — server pushes books to the client one at a time
rpc StreamBooks(StreamBooksRequest) returns (stream Book);

// Partial-update pattern using proto3 optional fields
message UpdateBookRequest {
  string id = 1;
  optional string title = 2;       // HasField() tells server "was this set?"
  optional int64 price_cents = 3;
  optional BookStatus status = 4;
}

// Rich nested message, enum, map, and repeated fields
message Book {
  string id = 1;
  Author author = 3;               // nested message
  Genre genre = 5;                 // enum
  repeated string tags = 9;        // list
  map<string, string> metadata = 10; // dictionary
}
```

---

## buf workflow

```bash
# Lint proto files for style / naming violations
make lint-proto     # buf lint

# Format proto files (idempotent)
make format-proto   # buf format -w

# Detect backward-incompatible changes vs. main branch
make breaking       # buf breaking --against '.git#branch=main'

# Compile proto files to verify they parse cleanly
make buf-build      # buf build -o /dev/null

# Generate code via BSR remote plugins (no local protoc needed)
make generate       # buf generate
```

---

## Available make targets

```
make help
```

---

## How namespace packages work here

`src/bookstore/` and `gen/python/bookstore/` both contribute to the `bookstore` Python namespace (PEP 420 implicit namespace packages — neither directory has `__init__.py`).

With `PYTHONPATH=src:gen/python`:
- `from bookstore.v1 import bookstore_pb2` → resolves to `gen/python/bookstore/v1/`
- `from bookstore.server import BookstoreServicer` → resolves to `src/bookstore/server.py`

The `pyproject.toml` `[tool.pytest.ini_options] pythonpath` key sets this automatically for pytest.

---

## Documentation

| Doc | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | System architecture, component table, technology choices |
| [docs/dataflow.md](docs/dataflow.md) | Data flow diagrams, proto wire format, breaking-change detection |
| [docs/sequence.md](docs/sequence.md) | Per-RPC sequence diagrams, error handling, development workflow |
