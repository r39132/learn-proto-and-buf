"""
BookStore gRPC Client

Demonstrates how to call every RPC in BookstoreService:
  - Unary calls (Create, Get, Update, Delete, List, Search)
  - Server-streaming (StreamBooks)

Usage:
    uv run bookstore-client          # via project script
    uv run python -m bookstore.client
"""

from __future__ import annotations

import logging

import grpc

from bookstore.v1 import bookstore_pb2, bookstore_pb2_grpc

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

_DEFAULT_ADDR = "localhost:50051"


# ── Helper printers ─────────────────────────────────────────────────────────


def _print_book(book: bookstore_pb2.Book, prefix: str = "") -> None:
    genre_name = bookstore_pb2.Genre.Name(book.genre)
    status_name = bookstore_pb2.BookStatus.Name(book.status)
    print(
        f"{prefix}[{book.id[:8]}…] {book.title!r} "
        f"by {book.author.first_name} {book.author.last_name} "
        f"| genre={genre_name} status={status_name} "
        f"price=${book.price_cents / 100:.2f}"
    )


# ── Demo scenarios ──────────────────────────────────────────────────────────


def _demo_create(stub: bookstore_pb2_grpc.BookstoreServiceStub) -> list[str]:
    """Create a handful of books; return their IDs."""
    books_to_create = [
        bookstore_pb2.CreateBookRequest(
            title="Clean Code",
            author=bookstore_pb2.Author(first_name="Robert", last_name="Martin"),
            isbn="978-0-13-235088-4",
            genre=bookstore_pb2.GENRE_TECHNOLOGY,
            published_year=2008,
            price_cents=3999,
            tags=["programming", "best-practices"],
        ),
        bookstore_pb2.CreateBookRequest(
            title="The Pragmatic Programmer",
            author=bookstore_pb2.Author(first_name="Andrew", last_name="Hunt"),
            isbn="978-0-20-161622-4",
            genre=bookstore_pb2.GENRE_TECHNOLOGY,
            published_year=1999,
            price_cents=4499,
            tags=["programming", "career"],
        ),
        bookstore_pb2.CreateBookRequest(
            title="Sapiens",
            author=bookstore_pb2.Author(
                first_name="Yuval Noah",
                last_name="Harari",
                bio="Israeli public intellectual and professor",
            ),
            isbn="978-0-06-231609-7",
            genre=bookstore_pb2.GENRE_HISTORY,
            published_year=2011,
            price_cents=1599,
            tags=["history", "anthropology", "bestseller"],
        ),
        bookstore_pb2.CreateBookRequest(
            title="Dune",
            author=bookstore_pb2.Author(first_name="Frank", last_name="Herbert"),
            isbn="978-0-44-101082-5",
            genre=bookstore_pb2.GENRE_FICTION,
            published_year=1965,
            price_cents=999,
            tags=["sci-fi", "classic"],
        ),
    ]

    ids: list[str] = []
    print("\n── Create Books ──────────────────────────────────────────────")
    for req in books_to_create:
        resp = stub.CreateBook(req)
        ids.append(resp.book.id)
        _print_book(resp.book, prefix="  ✓ Created: ")

    return ids


def _demo_get(stub: bookstore_pb2_grpc.BookstoreServiceStub, book_id: str) -> None:
    print("\n── Get Book ──────────────────────────────────────────────────")
    resp = stub.GetBook(bookstore_pb2.GetBookRequest(id=book_id))
    _print_book(resp.book, prefix="  → ")


def _demo_update(stub: bookstore_pb2_grpc.BookstoreServiceStub, book_id: str) -> None:
    print("\n── Update Book (price + status) ──────────────────────────────")
    resp = stub.UpdateBook(
        bookstore_pb2.UpdateBookRequest(
            id=book_id,
            price_cents=2999,
            status=bookstore_pb2.BOOK_STATUS_RESERVED,
            tags=["programming", "best-practices", "updated"],
        )
    )
    _print_book(resp.book, prefix="  ✓ Updated: ")


def _demo_list(stub: bookstore_pb2_grpc.BookstoreServiceStub) -> None:
    print("\n── List Books (all) ──────────────────────────────────────────")
    resp = stub.ListBooks(bookstore_pb2.ListBooksRequest(page_size=10))
    for book in resp.books:
        _print_book(book, prefix="  • ")
    print(f"  Total: {resp.total_count}  next_page_token={resp.next_page_token!r}")


def _demo_list_by_genre(
    stub: bookstore_pb2_grpc.BookstoreServiceStub,
    genre: bookstore_pb2.Genre.ValueType,
) -> None:
    genre_name = bookstore_pb2.Genre.Name(genre)
    print(f"\n── List Books (genre={genre_name}) ─────────────────────────────")
    resp = stub.ListBooks(
        bookstore_pb2.ListBooksRequest(
            page_size=10,
            genre_filter=genre,
        )
    )
    for book in resp.books:
        _print_book(book, prefix="  • ")


def _demo_search(stub: bookstore_pb2_grpc.BookstoreServiceStub, query: str) -> None:
    print(f"\n── Search Books (query={query!r}) ───────────────────────────────")
    resp = stub.SearchBooks(bookstore_pb2.SearchBooksRequest(query=query, page_size=5))
    for book in resp.books:
        _print_book(book, prefix="  🔍 ")


def _demo_stream(stub: bookstore_pb2_grpc.BookstoreServiceStub) -> None:
    print("\n── Stream Books (server-streaming) ────────────────────────────")
    stream_req = bookstore_pb2.StreamBooksRequest(limit=10)
    for resp in stub.StreamBooks(stream_req):
        _print_book(resp.book, prefix="  📡 streamed: ")


def _demo_delete(stub: bookstore_pb2_grpc.BookstoreServiceStub, book_id: str) -> None:
    print("\n── Delete Book ──────────────────────────────────────────────")
    stub.DeleteBook(bookstore_pb2.DeleteBookRequest(id=book_id))
    print(f"  ✓ Deleted book {book_id[:8]}…")


def _demo_error_handling(stub: bookstore_pb2_grpc.BookstoreServiceStub) -> None:
    print("\n── Error Handling (NOT_FOUND) ────────────────────────────────")
    try:
        stub.GetBook(bookstore_pb2.GetBookRequest(id="does-not-exist"))
    except grpc.RpcError as exc:
        rpc_exc = exc  # type: ignore[assignment]
        print(f"  ✓ Caught expected error: code={rpc_exc.code().name} details={rpc_exc.details()!r}")


# ── Entry point ─────────────────────────────────────────────────────────────


def run(addr: str = _DEFAULT_ADDR) -> None:
    with grpc.insecure_channel(addr) as channel:
        stub = bookstore_pb2_grpc.BookstoreServiceStub(channel)

        print(f"\n{'='*60}")
        print(" BookStore gRPC Client Demo")
        print(f"{'='*60}")

        book_ids = _demo_create(stub)

        _demo_get(stub, book_ids[0])
        _demo_update(stub, book_ids[0])
        _demo_list(stub)
        _demo_list_by_genre(stub, bookstore_pb2.GENRE_TECHNOLOGY)
        _demo_search(stub, "clean")
        _demo_stream(stub)
        _demo_delete(stub, book_ids[-1])
        _demo_error_handling(stub)

        print(f"\n{'='*60}")
        print(" Demo complete!")
        print(f"{'='*60}\n")


if __name__ == "__main__":
    run()
