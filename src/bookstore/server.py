"""
BookStore gRPC Server

Implements BookstoreService with an in-memory store.
Demonstrates:
  - Unary RPCs (Create, Get, Update, Delete, List, Search)
  - Server-streaming RPC (StreamBooks)
  - Proper error status codes
  - Graceful shutdown

Usage:
    uv run bookstore-server          # via project script
    uv run python -m bookstore.server
"""

from __future__ import annotations

import logging
import signal
import sys
import time
import uuid
from collections.abc import Generator, Iterator
from concurrent import futures
from typing import Any

import grpc
from grpc import ServicerContext

# Import the generated protobuf / gRPC modules.
# They live under gen/python/, which is included in the uv package path.
from bookstore.v1 import bookstore_pb2, bookstore_pb2_grpc

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ── In-memory store ────────────────────────────────────────────────────────────

# Simple dict keyed by book ID.  In production this would be a database.
_STORE: dict[str, bookstore_pb2.Book] = {}

_DEFAULT_PORT = 50051
_MAX_WORKERS = 10


# ── Servicer Implementation ────────────────────────────────────────────────────


class BookstoreServicer(bookstore_pb2_grpc.BookstoreServiceServicer):
    """Implements the BookstoreService defined in bookstore.proto."""

    # ── Unary RPCs ──────────────────────────────────────────────────────────

    def CreateBook(
        self,
        request: bookstore_pb2.CreateBookRequest,
        context: ServicerContext,
    ) -> bookstore_pb2.CreateBookResponse:
        if not request.title:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "title is required")
        if not request.isbn:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "isbn is required")
        if not request.author.first_name or not request.author.last_name:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "author first_name and last_name are required")

        # Prevent duplicate ISBNs.
        for existing in _STORE.values():
            if existing.isbn == request.isbn:
                context.abort(grpc.StatusCode.ALREADY_EXISTS, f"book with ISBN {request.isbn!r} already exists")

        book_id = str(uuid.uuid4())
        book = bookstore_pb2.Book(
            id=book_id,
            title=request.title,
            author=request.author,
            isbn=request.isbn,
            genre=request.genre,
            published_year=request.published_year,
            price_cents=request.price_cents,
            status=bookstore_pb2.BOOK_STATUS_AVAILABLE,
            tags=request.tags,
            metadata=dict(request.metadata),
        )
        _STORE[book_id] = book
        logger.info("Created book id=%s title=%r", book_id, book.title)
        return bookstore_pb2.CreateBookResponse(book=book)

    def GetBook(
        self,
        request: bookstore_pb2.GetBookRequest,
        context: ServicerContext,
    ) -> bookstore_pb2.GetBookResponse:
        book = _STORE.get(request.id)
        if book is None:
            context.abort(grpc.StatusCode.NOT_FOUND, f"book {request.id!r} not found")
        return bookstore_pb2.GetBookResponse(book=book)

    def UpdateBook(
        self,
        request: bookstore_pb2.UpdateBookRequest,
        context: ServicerContext,
    ) -> bookstore_pb2.UpdateBookResponse:
        book = _STORE.get(request.id)
        if book is None:
            context.abort(grpc.StatusCode.NOT_FOUND, f"book {request.id!r} not found")

        # Build a mutable copy then write back — proto messages are value objects.
        updated = bookstore_pb2.Book()
        updated.CopyFrom(book)

        if request.HasField("title"):
            updated.title = request.title
        if request.HasField("price_cents"):
            updated.price_cents = request.price_cents
        if request.HasField("status"):
            updated.status = request.status
        if request.tags:
            del updated.tags[:]
            updated.tags.extend(request.tags)

        _STORE[request.id] = updated
        logger.info("Updated book id=%s", request.id)
        return bookstore_pb2.UpdateBookResponse(book=updated)

    def DeleteBook(
        self,
        request: bookstore_pb2.DeleteBookRequest,
        context: ServicerContext,
    ) -> bookstore_pb2.DeleteBookResponse:
        if request.id not in _STORE:
            context.abort(grpc.StatusCode.NOT_FOUND, f"book {request.id!r} not found")
        del _STORE[request.id]
        logger.info("Deleted book id=%s", request.id)
        return bookstore_pb2.DeleteBookResponse()

    def ListBooks(
        self,
        request: bookstore_pb2.ListBooksRequest,
        context: ServicerContext,
    ) -> bookstore_pb2.ListBooksResponse:
        page_size = max(1, min(request.page_size or 20, 100))

        books = list(_STORE.values())

        # Apply filters.
        if request.genre_filter != bookstore_pb2.GENRE_UNSPECIFIED:
            books = [b for b in books if b.genre == request.genre_filter]
        if request.status_filter != bookstore_pb2.BOOK_STATUS_UNSPECIFIED:
            books = [b for b in books if b.status == request.status_filter]

        total = len(books)

        # Simple cursor-based pagination: cursor = start index as string.
        start = int(request.page_token) if request.page_token else 0
        page = books[start : start + page_size]
        next_token = str(start + page_size) if (start + page_size) < total else ""

        return bookstore_pb2.ListBooksResponse(
            books=page,
            next_page_token=next_token,
            total_count=total,
        )

    def SearchBooks(
        self,
        request: bookstore_pb2.SearchBooksRequest,
        context: ServicerContext,
    ) -> bookstore_pb2.SearchBooksResponse:
        if not request.query:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "query must not be empty")

        query = request.query.lower()
        page_size = max(1, min(request.page_size or 20, 100))

        matched = [
            b
            for b in _STORE.values()
            if query in b.title.lower()
            or query in b.author.first_name.lower()
            or query in b.author.last_name.lower()
        ]

        start = int(request.page_token) if request.page_token else 0
        page = matched[start : start + page_size]
        next_token = str(start + page_size) if (start + page_size) < len(matched) else ""

        return bookstore_pb2.SearchBooksResponse(books=page, next_page_token=next_token)

    # ── Server-streaming RPC ────────────────────────────────────────────────

    def StreamBooks(
        self,
        request: bookstore_pb2.StreamBooksRequest,
        context: ServicerContext,
    ) -> Generator[bookstore_pb2.StreamBooksResponse, None, None]:
        """Streams books to the client one by one, with a short delay to simulate
        a live feed.  The client can cancel at any time; we respect context.is_active().
        """
        books = list(_STORE.values())

        if request.genre_filter != bookstore_pb2.GENRE_UNSPECIFIED:
            books = [b for b in books if b.genre == request.genre_filter]

        limit = request.limit if request.limit > 0 else len(books)

        logger.info("StreamBooks: sending up to %d books", limit)
        for i, book in enumerate(books[:limit]):
            if not context.is_active():
                logger.info("StreamBooks: client disconnected, stopping")
                break
            yield bookstore_pb2.StreamBooksResponse(book=book)
            # Small delay simulates a live data feed.
            time.sleep(0.05)

        logger.info("StreamBooks: stream complete")


# ── Server bootstrap ───────────────────────────────────────────────────────────


def build_server(port: int = _DEFAULT_PORT) -> grpc.Server:
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=_MAX_WORKERS))
    bookstore_pb2_grpc.add_BookstoreServiceServicer_to_server(BookstoreServicer(), server)
    listen_addr = f"[::]:{port}"
    server.add_insecure_port(listen_addr)
    return server


def serve(port: int = _DEFAULT_PORT) -> None:
    server = build_server(port)
    server.start()
    logger.info("BookStore server listening on port %d", port)

    # Graceful shutdown on SIGTERM / SIGINT.
    def _shutdown(sig: int, frame: Any) -> None:
        logger.info("Received signal %d, shutting down gracefully…", sig)
        server.stop(grace=5).wait()
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
