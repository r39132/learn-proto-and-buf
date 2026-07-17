# Architecture

This document describes the high-level architecture of the **BookStore gRPC** project — a learning project for proto3, buf, and Python gRPC.

---

## System Architecture

```mermaid
graph TB
    subgraph Dev["Developer Workstation"]
        Proto["proto/bookstore/v1/\nbookstore.proto"]
        Buf["buf CLI\nbuf.yaml · buf.gen.yaml"]
        Gen["gen/python/bookstore/v1/\n_pb2.py · _pb2_grpc.py · _pb2.pyi"]
        Src["src/bookstore/\nserver.py · client.py"]

        Proto -->|"buf lint\nbuf format\nbuf breaking"| Buf
        Proto -->|"buf generate\n(remote BSR plugins)\nor make generate-local\n(grpcio-tools)"| Gen
        Gen -->|"import"| Src
    end

    subgraph Runtime["Runtime"]
        Server["BookStore gRPC Server\n:50051"]
        Client["gRPC Client\n(demo / SDK)"]
        Store["In-Memory Store\n(dict[id → Book])"]

        Client -->|"gRPC over HTTP/2"| Server
        Server -->|"read / write"| Store
    end

    Src -->|"uv run"| Runtime
```

---

## Component Overview

| Component | Location | Role |
|---|---|---|
| **Proto schema** | `proto/bookstore/v1/bookstore.proto` | Single source of truth — defines all messages, enums, and the service contract |
| **buf workspace** | `buf.yaml` | Enables `buf lint`, `buf format`, and `buf breaking` on the `proto/` module |
| **buf codegen** | `buf.gen.yaml` | Drives `buf generate` using BSR remote plugins to produce Python stubs |
| **Generated stubs** | `gen/python/bookstore/v1/` | Auto-generated; **never edit by hand**. Committed so the project works without running `buf generate` first |
| **gRPC server** | `src/bookstore/server.py` | `BookstoreServicer` implements every RPC; stores books in a process-local dict |
| **gRPC client** | `src/bookstore/client.py` | Demo client that exercises all RPCs; doubles as runnable documentation |
| **Tests** | `tests/test_server.py` | Starts a real server on port 50099; 20 tests covering happy paths and error paths |
| **Makefile** | `Makefile` | Convenience targets: `setup`, `generate-local`, `lint`, `lint-proto`, `test`, `server`, `client` |

---

## Layer Diagram

```mermaid
graph LR
    subgraph Schema["Schema Layer (buf + proto3)"]
        A["bookstore.proto\nMessages · Enums · Service"]
        B["buf lint\nSTANDARD rules"]
        C["buf breaking\nFILE rules"]
        A --- B
        A --- C
    end

    subgraph Codegen["Code Generation Layer"]
        D["buf generate\nor grpcio-tools"]
        E["bookstore_pb2.py\n(message classes)"]
        F["bookstore_pb2_grpc.py\n(Stub + Servicer)"]
        G["bookstore_pb2.pyi\n(type stubs)"]
        D --> E & F & G
    end

    subgraph App["Application Layer (Python)"]
        H["BookstoreServicer\n(server.py)"]
        I["BookstoreServiceStub\n(client.py)"]
        E & F --> H & I
    end

    subgraph Transport["Transport Layer"]
        J["gRPC / HTTP2\nChannel :50051"]
        H --- J
        I --- J
    end

    Schema -->|proto| Codegen
```

---

## Technology Choices

### pyenv
Pins the Python version via `.python-version` (currently `3.13.3`). Anyone who clones the repo and has `pyenv` installed automatically uses the correct interpreter.

### uv
Replaces pip + virtualenv + pip-tools in one fast tool. `uv sync --all-groups` installs both runtime and dev dependencies from `uv.lock` in seconds.

### proto3
The language for defining the service schema. Key features used in this project:
- `message` — structured data types
- `enum` — closed sets of named values with mandatory zero value
- `repeated` — lists
- `map<K,V>` — dictionaries
- `optional` — explicit presence tracking (proto3 optional fields)
- `stream` — server-side streaming

### buf
The modern Protobuf toolchain. Provides:
- **`buf lint`** — Enforces naming conventions (e.g. enum zero value must end in `_UNSPECIFIED`)
- **`buf format`** — Canonical `.proto` formatting
- **`buf breaking`** — Detects backward-incompatible changes (e.g. field type changes, field removal)
- **`buf generate`** — Runs codegen plugins; supports both local and remote (BSR) plugins
- **BSR (Buf Schema Registry)** — Central registry for publishing and consuming proto modules

### gRPC
High-performance RPC framework using HTTP/2 and Protocol Buffers. Features demonstrated:
- Unary RPC (request → response)
- Server-streaming RPC (`stream Book` return type)
- Proper error status codes (`NOT_FOUND`, `INVALID_ARGUMENT`, `ALREADY_EXISTS`)
