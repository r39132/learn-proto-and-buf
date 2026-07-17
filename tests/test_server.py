"""
Tests for BookstoreService — runs a real in-memory gRPC server on a local port.

pytest is invoked via:  make test  (or: uv run pytest)

The tests cover:
  - CRUD happy paths
  - Validation / error paths (INVALID_ARGUMENT, NOT_FOUND, ALREADY_EXISTS)
  - Pagination
  - Full-text search
  - Server-streaming
"""

from __future__ import annotations

import threading
import time

import grpc
import pytest

from bookstore.v1 import bookstore_pb2, bookstore_pb2_grpc
from bookstore.server import _STORE, build_server  # noqa: PLC2701 (private import OK in tests)

# ── Fixtures ────────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def clear_store():
    """Wipe the in-memory store before every test to ensure isolation."""
    _STORE.clear()
    yield
    _STORE.clear()


@pytest.fixture(scope="module")
def grpc_server():
    """Start a gRPC server on a free port for the whole module, shut it down at the end."""
    port = 50099  # Use a non-default port to avoid conflicts with a running server.
    server = build_server(port=port)
    server.start()
    yield port
    server.stop(grace=0)


@pytest.fixture(scope="module")
def stub(grpc_server):
    """Return a gRPC stub connected to the module-scoped test server."""
    channel = grpc.insecure_channel(f"localhost:{grpc_server}")
    yield bookstore_pb2_grpc.BookstoreServiceStub(channel)
    channel.close()


# ── Helpers ──────────────────────────────────────────────────────────────────


def _make_book_request(**kwargs) -> bookstore_pb2.CreateBookRequest:
    defaults = dict(
        title="Default Title",
        author=bookstore_pb2.Author(first_name="John", last_name="Doe"),
        isbn="978-0-00-000000-0",
        genre=bookstore_pb2.GENRE_FICTION,
        published_year=2024,
        price_cents=999,
    )
    defaults.update(kwargs)
    return bookstore_pb2.CreateBookRequest(**defaults)


def _create(stub, **kwargs) -> bookstore_pb2.Book:
    return stub.CreateBook(_make_book_request(**kwargs)).book


# ── CreateBook ───────────────────────────────────────────────────────────────


def test_create_book_returns_id(stub):
    book = _create(stub, title="My Book", isbn="978-0-00-000000-1")
    assert book.id  # UUID assigned
    assert book.title == "My Book"
    assert book.status == bookstore_pb2.BOOK_STATUS_AVAILABLE


def test_create_book_duplicate_isbn_raises(stub):
    _create(stub, isbn="978-0-00-000001-0", title="First")
    with pytest.raises(grpc.RpcError) as exc_info:
        _create(stub, isbn="978-0-00-000001-0", title="Second")
    assert exc_info.value.code() == grpc.StatusCode.ALREADY_EXISTS


def test_create_book_missing_title_raises(stub):
    req = bookstore_pb2.CreateBookRequest(
        author=bookstore_pb2.Author(first_name="A", last_name="B"),
        isbn="978-0-00-000002-0",
    )
    with pytest.raises(grpc.RpcError) as exc_info:
        stub.CreateBook(req)
    assert exc_info.value.code() == grpc.StatusCode.INVALID_ARGUMENT


def test_create_book_missing_isbn_raises(stub):
    req = bookstore_pb2.CreateBookRequest(
        title="A Book",
        author=bookstore_pb2.Author(first_name="A", last_name="B"),
    )
    with pytest.raises(grpc.RpcError) as exc_info:
        stub.CreateBook(req)
    assert exc_info.value.code() == grpc.StatusCode.INVALID_ARGUMENT


# ── GetBook ───────────────────────────────────────────────────────────────────


def test_get_book_returns_correct_book(stub):
    book = _create(stub, isbn="978-0-00-000003-0", title="Getting Book")
    resp = stub.GetBook(bookstore_pb2.GetBookRequest(id=book.id))
    assert resp.book.id == book.id
    assert resp.book.title == "Getting Book"


def test_get_book_not_found_raises(stub):
    with pytest.raises(grpc.RpcError) as exc_info:
        stub.GetBook(bookstore_pb2.GetBookRequest(id="does-not-exist"))
    assert exc_info.value.code() == grpc.StatusCode.NOT_FOUND


# ── UpdateBook ────────────────────────────────────────────────────────────────


def test_update_book_price(stub):
    book = _create(stub, isbn="978-0-00-000004-0", price_cents=1000)
    updated = stub.UpdateBook(
        bookstore_pb2.UpdateBookRequest(id=book.id, price_cents=2000)
    ).book
    assert updated.price_cents == 2000
    assert updated.title == book.title  # unchanged


def test_update_book_status(stub):
    book = _create(stub, isbn="978-0-00-000005-0")
    updated = stub.UpdateBook(
        bookstore_pb2.UpdateBookRequest(id=book.id, status=bookstore_pb2.BOOK_STATUS_CHECKED_OUT)
    ).book
    assert updated.status == bookstore_pb2.BOOK_STATUS_CHECKED_OUT


def test_update_book_not_found_raises(stub):
    with pytest.raises(grpc.RpcError) as exc_info:
        stub.UpdateBook(bookstore_pb2.UpdateBookRequest(id="nope", price_cents=100))
    assert exc_info.value.code() == grpc.StatusCode.NOT_FOUND


# ── DeleteBook ────────────────────────────────────────────────────────────────


def test_delete_book_removes_it(stub):
    book = _create(stub, isbn="978-0-00-000006-0")
    stub.DeleteBook(bookstore_pb2.DeleteBookRequest(id=book.id))
    with pytest.raises(grpc.RpcError) as exc_info:
        stub.GetBook(bookstore_pb2.GetBookRequest(id=book.id))
    assert exc_info.value.code() == grpc.StatusCode.NOT_FOUND


def test_delete_book_not_found_raises(stub):
    with pytest.raises(grpc.RpcError) as exc_info:
        stub.DeleteBook(bookstore_pb2.DeleteBookRequest(id="ghost"))
    assert exc_info.value.code() == grpc.StatusCode.NOT_FOUND


# ── ListBooks ─────────────────────────────────────────────────────────────────


def test_list_books_returns_all(stub):
    for i in range(3):
        _create(stub, isbn=f"978-0-00-000010-{i}", title=f"Book {i}")
    resp = stub.ListBooks(bookstore_pb2.ListBooksRequest(page_size=10))
    assert len(resp.books) == 3
    assert resp.total_count == 3


def test_list_books_genre_filter(stub):
    _create(stub, isbn="978-0-00-000020-0", genre=bookstore_pb2.GENRE_FICTION)
    _create(stub, isbn="978-0-00-000020-1", genre=bookstore_pb2.GENRE_TECHNOLOGY)
    _create(stub, isbn="978-0-00-000020-2", genre=bookstore_pb2.GENRE_FICTION)
    resp = stub.ListBooks(
        bookstore_pb2.ListBooksRequest(page_size=10, genre_filter=bookstore_pb2.GENRE_FICTION)
    )
    assert len(resp.books) == 2
    assert all(b.genre == bookstore_pb2.GENRE_FICTION for b in resp.books)


def test_list_books_pagination(stub):
    for i in range(5):
        _create(stub, isbn=f"978-0-00-000030-{i}", title=f"Paged {i}")
    # First page.
    resp1 = stub.ListBooks(bookstore_pb2.ListBooksRequest(page_size=3))
    assert len(resp1.books) == 3
    assert resp1.next_page_token != ""
    # Second page.
    resp2 = stub.ListBooks(
        bookstore_pb2.ListBooksRequest(page_size=3, page_token=resp1.next_page_token)
    )
    assert len(resp2.books) == 2
    assert resp2.next_page_token == ""


# ── SearchBooks ───────────────────────────────────────────────────────────────


def test_search_books_by_title(stub):
    _create(stub, isbn="978-0-00-000040-0", title="Python Crash Course")
    _create(stub, isbn="978-0-00-000040-1", title="Learning Python")
    _create(stub, isbn="978-0-00-000040-2", title="Clean Code")
    resp = stub.SearchBooks(bookstore_pb2.SearchBooksRequest(query="python", page_size=10))
    assert len(resp.books) == 2


def test_search_books_by_author(stub):
    _create(
        stub,
        isbn="978-0-00-000041-0",
        title="Some Book",
        author=bookstore_pb2.Author(first_name="Martin", last_name="Fowler"),
    )
    _create(stub, isbn="978-0-00-000041-1", title="Other Book")
    resp = stub.SearchBooks(bookstore_pb2.SearchBooksRequest(query="fowler", page_size=10))
    assert len(resp.books) == 1
    assert resp.books[0].author.last_name == "Fowler"


def test_search_books_empty_query_raises(stub):
    with pytest.raises(grpc.RpcError) as exc_info:
        stub.SearchBooks(bookstore_pb2.SearchBooksRequest(query="", page_size=10))
    assert exc_info.value.code() == grpc.StatusCode.INVALID_ARGUMENT


# ── StreamBooks ───────────────────────────────────────────────────────────────


def test_stream_books_returns_all(stub):
    for i in range(4):
        _create(stub, isbn=f"978-0-00-000050-{i}", title=f"Stream {i}")
    streamed = list(stub.StreamBooks(bookstore_pb2.StreamBooksRequest()))
    assert len(streamed) == 4
    assert all(isinstance(r, bookstore_pb2.StreamBooksResponse) for r in streamed)


def test_stream_books_genre_filter(stub):
    _create(stub, isbn="978-0-00-000060-0", genre=bookstore_pb2.GENRE_SCIENCE)
    _create(stub, isbn="978-0-00-000060-1", genre=bookstore_pb2.GENRE_HISTORY)
    _create(stub, isbn="978-0-00-000060-2", genre=bookstore_pb2.GENRE_SCIENCE)
    streamed = list(
        stub.StreamBooks(bookstore_pb2.StreamBooksRequest(genre_filter=bookstore_pb2.GENRE_SCIENCE))
    )
    assert len(streamed) == 2
    assert all(r.book.genre == bookstore_pb2.GENRE_SCIENCE for r in streamed)


def test_stream_books_limit(stub):
    for i in range(6):
        _create(stub, isbn=f"978-0-00-000070-{i}", title=f"Limited {i}")
    streamed = list(stub.StreamBooks(bookstore_pb2.StreamBooksRequest(limit=3)))
    assert len(streamed) == 3
