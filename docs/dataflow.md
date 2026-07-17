# Data Flow

This document traces how data moves through the system — from `.proto` definition to network wire format to Python objects — and how each RPC transforms data.

---

## Development-Time Data Flow (Schema → Code → Application)

```mermaid
flowchart TD
    A["📄 bookstore.proto\nProto3 schema"] -->|"buf lint"| B{{"Lint check\nSTANDARD rules"}}
    B -->|pass| C["📄 bookstore.proto\n(validated)"]
    B -->|fail| ERR1["❌ Lint error\ne.g. enum zero value\nmissing _UNSPECIFIED"]

    C -->|"buf generate\nor make generate-local"| D["🔧 protoc-gen-python\n+ grpc_python"]
    D --> E["📦 gen/python/bookstore/v1/\nbookstore_pb2.py\nbookstore_pb2_grpc.py\nbookstore_pb2.pyi"]

    E -->|"import in"| F["src/bookstore/server.py\nBookstoreServicer"]
    E -->|"import in"| G["src/bookstore/client.py\nBookstoreServiceStub"]
```

---

## Runtime Data Flow — Unary RPC (CreateBook)

```mermaid
flowchart LR
    subgraph Client
        C1["Python dict / kwargs"]
        C2["CreateBookRequest\n(protobuf message)"]
        C3["Channel.invoke_unary_unary\nHTTP/2 POST\n/bookstore.v1.BookstoreService/CreateBook"]
        C1 -->|"stub.CreateBook(req)"| C2
        C2 -->|"serialized bytes\nover HTTP/2"| C3
    end

    subgraph Wire
        W["Binary-encoded\nProtocol Buffer\n(length-prefixed)"]
        C3 -->|"send"| W
        W -->|"recv"| S3
    end

    subgraph Server["Server (BookstoreServicer)"]
        S3["gRPC framework\ndeserializes bytes"]
        S4["CreateBook(request, context)"]
        S5["Validate fields\n(title, isbn, author)"]
        S6["uuid.uuid4() → id"]
        S7["Build Book message"]
        S8["_STORE[id] = book"]
        S9["CreateBookResponse(book=book)"]
        S3 --> S4 --> S5 --> S6 --> S7 --> S8 --> S9
        S9 -->|"serialized back"| W2["Binary-encoded\nProtocol Buffer"]
    end

    W2 -->|"returned to"| C4["CreateBookResponse\n(protobuf message)"]
    C4 --> C5["resp.book.id  ← UUID\nresp.book.title  ← 'Clean Code'\nresp.book.status ← AVAILABLE"]
```

---

## Runtime Data Flow — Server-Streaming RPC (StreamBooks)

```mermaid
sequenceDiagram
    participant Client
    participant Channel as gRPC Channel<br/>(HTTP/2)
    participant Server

    Client->>Channel: StreamBooks(StreamBooksRequest{limit=3})
    Channel->>Server: HEADERS frame (open stream)

    loop For each matching book
        Server->>Channel: DATA frame (Book message bytes)
        Channel->>Client: yield Book
        Client->>Client: process book
    end

    Server->>Channel: DATA frame + END_STREAM flag
    Channel->>Client: StopIteration (stream exhausted)
```

---

## Protobuf Serialization Data Flow

```mermaid
flowchart TD
    A["Python object\nBook(id='abc', title='Clean Code', price_cents=3999)"]
    B["SerializeToString()\nfield tag + wire type + value"]
    C["Binary bytes\n0x0a 0x03 61 62 63  ← id field\n0x12 0x0a 43 6c 65 61 6e...  ← title\n..."]
    D["HTTP/2 DATA frame\n5-byte gRPC prefix\n+ serialized bytes"]
    E["Deserialization\nParseFromString(data)"]
    F["Python object\nBook(id='abc', title='Clean Code', ...)"]

    A -->|"protobuf encode"| B
    B -->|"bytes"| C
    C -->|"gRPC framing"| D
    D -->|"gRPC unframing"| C
    C -->|"bytes"| E
    E --> F
```

### Key protobuf wire format facts

| Field type | Wire type | Encoding |
|---|---|---|
| `string`, `bytes`, `message` | 2 (length-delimited) | varint length + raw bytes |
| `int32`, `int64`, `enum` | 0 (varint) | variable-length integer |
| `float` | 5 (32-bit) | 4 bytes little-endian |
| `double` | 1 (64-bit) | 8 bytes little-endian |
| `repeated` | repeated field tag + each value individually |
| `map<K,V>` | encoded as repeated `MapEntry` message |

---

## Data Flow Through buf's Breaking-Change Detection

```mermaid
flowchart TD
    A["Current branch\nbookstore.proto"] -->|"buf build"| B["Buf Image\n(FileDescriptorSet)"]
    C["Baseline\nmain branch .proto"] -->|"buf build"| D["Buf Image (baseline)"]
    B & D -->|"buf breaking --against .git#branch=main"| E{{"Compare\nFILE rules"}}
    E -->|"No breaking changes"| F["✅ CI passes"]
    E -->|"Breaking change detected"| G["❌ CI fails\ne.g.: Field 2 renamed\nField type changed\nMessage removed"]
```

### What counts as a breaking change (FILE rules)

| Change | Breaking? |
|---|---|
| Add a new field | ✅ Safe |
| Add a new enum value | ✅ Safe |
| Add a new RPC | ✅ Safe |
| Rename an existing field | ❌ Breaking |
| Change a field's number | ❌ Breaking |
| Change a field's type | ❌ Breaking |
| Remove a field | ❌ Breaking |
| Remove a message | ❌ Breaking |
| Remove an RPC | ❌ Breaking |

---

## In-Memory Store Data Model

```mermaid
erDiagram
    BOOK {
        string id PK "UUID v4"
        string title
        string isbn "ISBN-13"
        Genre genre "enum"
        int32 published_year
        int64 price_cents
        BookStatus status "enum"
        string[] tags "repeated"
        map metadata "map string string"
    }

    AUTHOR {
        string first_name
        string last_name
        string bio "optional"
    }

    BOOK ||--|| AUTHOR : "has one"
```
