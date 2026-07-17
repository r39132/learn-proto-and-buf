# Sequence Diagrams

Detailed sequence diagrams for every RPC in `BookstoreService`, plus the development workflow.

---

## Development Workflow — Proto to Running Service

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer
    participant pyenv
    participant uv
    participant buf
    participant grpcio as grpcio-tools
    participant pytest

    Dev->>pyenv: reads .python-version (3.13.3)
    pyenv-->>Dev: activates Python 3.13.3

    Dev->>uv: uv sync --all-groups
    uv-->>Dev: installs grpcio, grpcio-tools, pytest, ruff, mypy…

    Dev->>buf: buf lint proto/
    buf-->>Dev: ✓ STANDARD rules pass

    Dev->>grpcio: make generate-local<br/>(python -m grpc_tools.protoc)
    grpcio-->>Dev: gen/python/bookstore/v1/<br/>bookstore_pb2.py<br/>bookstore_pb2_grpc.py<br/>bookstore_pb2.pyi

    Dev->>pytest: uv run pytest tests/ -v
    pytest-->>Dev: 20 passed ✓
```

---

## CreateBook — Unary RPC

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant Ch as Channel<br/>(HTTP/2)
    participant S as BookstoreServicer

    C->>Ch: stub.CreateBook(CreateBookRequest{<br/>  title="Clean Code",<br/>  author={first="Robert", last="Martin"},<br/>  isbn="978-0-13-235088-4",<br/>  genre=TECHNOLOGY,<br/>  price_cents=3999<br/>})
    Ch->>S: deserialize → CreateBook(request, context)

    S->>S: validate: title ✓, isbn ✓, author ✓
    S->>S: check duplicate isbn → not found ✓
    S->>S: book_id = uuid4()
    S->>S: _STORE[book_id] = Book{...}
    S-->>Ch: CreateBookResponse{book=Book{id=<uuid>, status=AVAILABLE, ...}}
    Ch-->>C: resp.book.id, resp.book.status
```

---

## GetBook — Unary RPC (success + not-found paths)

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant S as BookstoreServicer

    Note over C,S: Happy path
    C->>S: GetBook{id="<uuid>"}
    S->>S: _STORE.get(id) → Book found
    S-->>C: GetBookResponse{book=Book{...}}

    Note over C,S: Not-found path
    C->>S: GetBook{id="does-not-exist"}
    S->>S: _STORE.get(id) → None
    S-->>C: ❌ StatusCode.NOT_FOUND<br/>"book 'does-not-exist' not found"
```

---

## UpdateBook — Partial Update (Unary RPC)

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant S as BookstoreServicer

    C->>S: UpdateBook{<br/>  id="<uuid>",<br/>  price_cents=2999,<br/>  status=RESERVED,<br/>  tags=["updated"]<br/>}
    S->>S: _STORE.get(id) → Book
    S->>S: book.CopyFrom(existing)
    S->>S: apply partial fields:<br/>  price_cents = 2999<br/>  status = RESERVED<br/>  tags = ["updated"]
    S->>S: _STORE[id] = updated_book
    S-->>C: UpdateBookResponse{book=updated_book}
```

---

## DeleteBook — Unary RPC

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant S as BookstoreServicer

    C->>S: DeleteBook{id="<uuid>"}
    S->>S: id in _STORE? → yes
    S->>S: del _STORE[id]
    S-->>C: DeleteBookResponse{} (empty = success)
```

---

## ListBooks — Paginated Unary RPC

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant S as BookstoreServicer

    Note over C,S: First page (5 books, page_size=3)
    C->>S: ListBooks{page_size=3, page_token=""}
    S->>S: filter by genre/status (none)
    S->>S: total=5, slice [0:3]
    S-->>C: ListBooksResponse{<br/>  books=[B1, B2, B3],<br/>  next_page_token="3",<br/>  total_count=5<br/>}

    Note over C,S: Second page
    C->>S: ListBooks{page_size=3, page_token="3"}
    S->>S: slice [3:6] → [B4, B5]
    S-->>C: ListBooksResponse{<br/>  books=[B4, B5],<br/>  next_page_token="",<br/>  total_count=5<br/>}
```

---

## SearchBooks — Full-Text Unary RPC

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant S as BookstoreServicer

    C->>S: SearchBooks{query="python", page_size=10}
    S->>S: query = "python".lower()
    loop Each book in _STORE
        S->>S: "python" in title.lower()?
        S->>S: "python" in author.first_name.lower()?
        S->>S: "python" in author.last_name.lower()?
    end
    S->>S: collect matched books
    S-->>C: SearchBooksResponse{books=[...matched...]}
```

---

## StreamBooks — Server-Streaming RPC

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant Ch as HTTP/2 Stream
    participant S as BookstoreServicer

    C->>Ch: StreamBooks{genre_filter=TECHNOLOGY, limit=10}
    Ch->>S: open server stream

    S->>S: filter books by TECHNOLOGY
    S->>S: slice to limit=10

    loop For each matching book (up to limit)
        S->>S: check context.is_active()
        alt stream is active
            S->>Ch: yield Book (DATA frame)
            Ch->>C: Book object via iterator
        else client cancelled
            S->>S: break loop
        end
        S->>S: time.sleep(0.05) ← simulate live feed
    end

    S->>Ch: return (END_STREAM)
    Ch->>C: StopIteration
```

---

## Error Handling Patterns

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant S as BookstoreServicer

    Note over C,S: INVALID_ARGUMENT — missing required field
    C->>S: CreateBook{title="", isbn="...", author={...}}
    S->>S: validate: title is empty
    S-->>C: ❌ INVALID_ARGUMENT "title is required"
    C->>C: catch grpc.RpcError<br/>exc.code() == INVALID_ARGUMENT

    Note over C,S: ALREADY_EXISTS — duplicate ISBN
    C->>S: CreateBook{isbn="978-x-xx-xxxxxx-x", ...}
    S->>S: scan store: isbn already exists
    S-->>C: ❌ ALREADY_EXISTS "book with ISBN '...' already exists"

    Note over C,S: NOT_FOUND — missing resource
    C->>S: GetBook{id="ghost-uuid"}
    S->>S: _STORE.get("ghost-uuid") → None
    S-->>C: ❌ NOT_FOUND "book 'ghost-uuid' not found"
```

---

## buf lint & Breaking-Change Detection

```mermaid
sequenceDiagram
    autonumber
    actor Dev
    participant buf
    participant git

    Note over Dev,git: Pre-commit / CI workflow

    Dev->>buf: buf lint proto/
    buf->>buf: check STANDARD rules:<br/>- enum values have _UNSPECIFIED prefix<br/>- RPC names are PascalCase<br/>- package matches directory structure
    alt All rules pass
        buf-->>Dev: ✓ exit 0
    else Rule violation
        buf-->>Dev: ❌ proto/bookstore/v1/bookstore.proto:1:1<br/>  enum value "GENRE_UNSPECIFIED" ...<br/>exit 1
    end

    Dev->>buf: buf breaking --against '.git#branch=main'
    buf->>git: checkout main → build image (baseline)
    buf->>buf: build current branch image
    buf->>buf: compare: field numbers, types, names
    alt No breaking changes
        buf-->>Dev: ✓ exit 0 (safe to merge)
    else Breaking change
        buf-->>Dev: ❌ Field "title" with tag 2 changed type<br/>exit 1 (block merge)
    end
```
