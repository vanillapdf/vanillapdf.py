"""Stress scenarios for the Python bindings.

Each scenario hammers one way the bindings can be used concurrently and fails
on a crash, a hang (both detected by the runner, since each scenario runs in
its own process), a wrong result, or an exception it does not list as an
expected outcome. The groups:

- close_*: close() an object while other threads are inside calls on it.
- shared_* / concurrent_*: use one object from many threads without closing.
- gc_* / shutdown_*: lifetimes driven by garbage collection and interpreter exit.
- the rest: shared helpers (signing keys, logging) and error paths under load.
"""
from __future__ import annotations

import gc
import threading
from collections.abc import Callable
from dataclasses import dataclass

from vanillapdf import (
    ArrayObject,
    Buffer,
    DictionaryObject,
    Document,
    DocumentSignatureSettings,
    File,
    InputOutputStream,
    IntegerObject,
    Logging,
    LoggingSeverity,
    MessageDigestAlgorithm,
    PageObject,
    PdfError,
    PKCS12Key,
    StreamObject,
)

from support import (
    SIGNING_KEY,
    SIGNING_KEY_PASSWORD,
    Context,
    ScenarioFailure,
    close_during_use,
    run_threads,
    worker_count,
)


@dataclass(frozen=True)
class Scenario:
    name: str
    run: Callable[[Context], None]
    rounds: int  # at scale 1.0


SCENARIOS: dict[str, Scenario] = {}


def scenario(rounds: int) -> Callable[[Callable[[Context], None]], Callable[[Context], None]]:
    def register(fn: Callable[[Context], None]) -> Callable[[Context], None]:
        SCENARIOS[fn.__name__] = Scenario(fn.__name__, fn, rounds)
        return fn
    return register


LARGE = 3000  # pages: initialize / traversal / save take long enough to race


# ---- close() while other threads are inside calls -------------------------

@scenario(rounds=300)
def close_file_during_initialize(ctx: Context) -> None:
    """The race that crashed before calls held their own handle reference."""
    path = ctx.pdf(LARGE)
    close_during_use(ctx, lambda: File.open(path), lambda f: f.initialize(), workers=1)


@scenario(rounds=300)
def close_file_during_object_reads(ctx: Context) -> None:
    path = ctx.pdf(LARGE)

    def open_file() -> File:
        f = File.open(path)
        f.initialize()
        return f

    def use(f: File) -> None:
        with f.get_indirect_object(ctx.rng.randint(1, LARGE), 0) as obj:
            obj.object_type  # noqa: B018 - the call is the point

    close_during_use(ctx, open_file, use, allowed=(ValueError, PdfError))


@scenario(rounds=200)
def close_document_during_page_traversal(ctx: Context) -> None:
    path = ctx.pdf(LARGE)

    def use(doc: Document) -> None:
        with doc.get_catalog() as catalog, catalog.get_pages() as pages:
            for index in range(0, len(pages), 97):
                with pages[index] as page, page.media_box as box:
                    if (box.upper_right_x, box.upper_right_y) != (612, 792):
                        raise ScenarioFailure(f"page {index}: wrong media box")

    close_during_use(ctx, lambda: Document.open(path), use, allowed=(ValueError, PdfError))


@scenario(rounds=150)
def close_document_during_save(ctx: Context) -> None:
    data = ctx.pdf_bytes(LARGE)
    close_during_use(ctx, lambda: Document.open_bytes(data), lambda doc: doc.save_bytes(),
                     budget=0.02)


@scenario(rounds=300)
def close_one_of_two_catalogs(ctx: Context) -> None:
    """Two capsules for one native catalog: closing either must not hurt
    calls through the other."""
    path = ctx.pdf(200)

    def open_catalogs() -> tuple[Document, object, object]:
        doc = Document.open(path)
        return doc, doc.get_catalog(), doc.get_catalog()

    def use(handles: tuple[Document, object, object]) -> None:
        catalog = handles[1 + ctx.rng.randint(0, 1)]
        with catalog.get_pages() as pages:  # type: ignore[attr-defined]
            if len(pages) != 201:
                raise ScenarioFailure(f"page count {len(pages)}")

    def close(handles: tuple[Document, object, object]) -> None:
        order = list(handles[1:])
        ctx.rng.shuffle(order)
        for handle in order:
            handle.close()  # type: ignore[attr-defined]
            ctx.pause()
        handles[0].close()

    close_during_use(ctx, open_catalogs, use, close, allowed=(ValueError, PdfError))


@scenario(rounds=300)
def close_parent_while_children_are_used(ctx: Context) -> None:
    """Objects taken from a File own their own references; closing the File
    under them must leave them usable or fail cleanly."""
    path = ctx.pdf(LARGE)

    def open_children() -> tuple[File, list[object]]:
        f = File.open(path)
        f.initialize()
        return f, [f.get_indirect_object(n, 0) for n in range(1, 40)]

    def use(handles: tuple[File, list[object]]) -> None:
        obj = handles[1][ctx.rng.randrange(len(handles[1]))]
        obj.to_pdf()  # type: ignore[attr-defined]

    def close(handles: tuple[File, list[object]]) -> None:
        handles[0].close()
        ctx.pause()
        for obj in handles[1]:
            obj.close()  # type: ignore[attr-defined]

    close_during_use(ctx, open_children, use, close, allowed=(ValueError, PdfError))


@scenario(rounds=300)
def close_dictionary_during_iteration(ctx: Context) -> None:
    def open_dictionary() -> DictionaryObject:
        dictionary = DictionaryObject.create()
        for n in range(200):
            with IntegerObject.create(n) as value:
                dictionary[f"Key{n}"] = value
        return dictionary

    def use(dictionary: DictionaryObject) -> None:
        for key, value in dictionary.items():
            key.close()
            value.close()
        if "Key7" in dictionary:
            dictionary["Key7"].close()

    close_during_use(ctx, open_dictionary, use)


@scenario(rounds=300)
def close_array_during_iteration(ctx: Context) -> None:
    def open_array() -> ArrayObject:
        array = ArrayObject.create()
        for n in range(300):
            with IntegerObject.create(n) as value:
                array.append(value)
        return array

    def use(array: ArrayObject) -> None:
        for item in array:
            item.close()

    close_during_use(ctx, open_array, use)


@scenario(rounds=300)
def close_stream_object_during_body_reads(ctx: Context) -> None:
    body = bytes(range(256)) * 4096  # 1 MiB

    def open_stream() -> StreamObject:
        stream = StreamObject.create()
        stream.body = body
        return stream

    def use(stream: StreamObject) -> None:
        if stream.body != body:
            raise ScenarioFailure("stream body changed")

    close_during_use(ctx, open_stream, use, budget=0.01)


@scenario(rounds=500)
def close_buffer_during_reads(ctx: Context) -> None:
    data = bytes(range(256)) * 4096

    def use(buffer: Buffer) -> None:
        if buffer.data != data:
            raise ScenarioFailure("buffer data changed")

    close_during_use(ctx, lambda: Buffer.create_from_data(data), use, budget=0.01)


@scenario(rounds=300)
def close_memory_stream_during_reads(ctx: Context) -> None:
    data = bytes(range(256)) * 1024

    def open_stream() -> InputOutputStream:
        stream = InputOutputStream.create_from_memory()
        with Buffer.create_from_data(data) as buffer:
            stream.write_buffer(buffer)
        stream.flush()
        return stream

    def use(stream: InputOutputStream) -> None:
        # Positions are per stream, so concurrent readers interleave: only the
        # absence of crashes and the read size are checked.
        stream.input_position = 0
        with stream.read_buffer(4096) as chunk:
            if len(chunk.data) > 4096:
                raise ScenarioFailure("read more than asked")

    close_during_use(ctx, open_stream, use)


# ---- many threads on one object, no close ---------------------------------

@scenario(rounds=3)
def shared_document_reads(ctx: Context) -> None:
    path = ctx.pdf(LARGE)
    with Document.open(path) as doc, doc.get_catalog() as catalog, catalog.get_pages() as pages:
        for _ in range(ctx.rounds):
            def read(index: int) -> None:
                for page_index in range(index, len(pages), 53):
                    with pages[page_index] as page, page.media_box as box:
                        if box.upper_right_y != 792:
                            raise ScenarioFailure(f"page {page_index}: wrong media box")
            run_threads(worker_count(), read)


@scenario(rounds=20)
def concurrent_dictionary_mutation(ctx: Context) -> None:
    """Writers insert and remove their own keys while readers iterate; every
    writer's surviving keys must be present at the end."""
    for _ in range(ctx.rounds):
        with DictionaryObject.create() as dictionary:
            threads = worker_count()

            def work(index: int) -> None:
                if index % 2:  # reader
                    for _ in range(50):
                        for key, value in dictionary.items():
                            key.close()
                            value.close()
                    return
                for n in range(200):
                    with IntegerObject.create(n) as value:
                        dictionary[f"W{index}K{n}"] = value
                for n in range(0, 200, 2):
                    del dictionary[f"W{index}K{n}"]

            run_threads(threads, work)
            for index in range(0, threads, 2):
                for n in range(1, 200, 2):
                    if f"W{index}K{n}" not in dictionary:
                        raise ScenarioFailure(f"lost key W{index}K{n}")
            expected = (threads + 1) // 2 * 100
            if len(dictionary) != expected:
                raise ScenarioFailure(f"{len(dictionary)} keys, expected {expected}")


@scenario(rounds=20)
def concurrent_array_appends(ctx: Context) -> None:
    for _ in range(ctx.rounds):
        with ArrayObject.create() as array:
            threads = worker_count()

            def append(index: int) -> None:
                for n in range(300):
                    with IntegerObject.create(index * 1000 + n) as value:
                        array.append(value)
                for item in array:
                    item.close()

            run_threads(threads, append)
            if len(array) != threads * 300:
                raise ScenarioFailure(f"{len(array)} items, expected {threads * 300}")


@scenario(rounds=10)
def concurrent_page_appends(ctx: Context) -> None:
    path = ctx.pdf(10)
    for _ in range(ctx.rounds):
        with Document.open(path) as doc, doc.get_catalog() as catalog, catalog.get_pages() as pages:
            before = len(pages)
            threads = worker_count()

            def append(index: int) -> None:
                for _ in range(25):
                    with PageObject.create_from_document(doc) as page:
                        pages.append(page)

            run_threads(threads, append)
            if len(pages) != before + threads * 25:
                raise ScenarioFailure(f"{len(pages)} pages, expected {before + threads * 25}")
            with Document.open_bytes(doc.save_bytes()) as saved:
                with saved.get_catalog() as saved_catalog, saved_catalog.get_pages() as saved_pages:
                    if len(saved_pages) != len(pages):
                        raise ScenarioFailure("saved page count differs")


@scenario(rounds=10)
def concurrent_saves_of_one_document(ctx: Context) -> None:
    """Several threads save the same document at once, one keeps mutating it."""
    data = ctx.pdf_bytes(500)
    for _ in range(ctx.rounds):
        with Document.open_bytes(data) as doc:
            stop = threading.Event()

            def save(index: int) -> None:
                if index == 0:
                    try:
                        with doc.get_catalog() as catalog, catalog.get_pages() as pages:
                            for _ in range(20):
                                with PageObject.create_from_document(doc) as page:
                                    pages.append(page)
                    finally:
                        stop.set()  # a failure here must not leave the savers spinning
                    return
                while not stop.is_set():
                    saved = doc.save_bytes()
                    with Document.open_bytes(saved) as reopened:
                        with reopened.get_catalog() as catalog, catalog.get_pages() as pages:
                            if not 501 <= len(pages) <= 521:
                                raise ScenarioFailure(f"saved copy has {len(pages)} pages")

            run_threads(worker_count(), save)


@scenario(rounds=5)
def concurrent_open_close_of_one_path(ctx: Context) -> None:
    """The native document registry is keyed by File*: churn it from many threads."""
    path = ctx.pdf(50)
    for _ in range(ctx.rounds):
        def churn(index: int) -> None:
            for _ in range(40):
                if index % 2:
                    with Document.open(path) as doc, doc.get_catalog() as catalog:
                        with catalog.get_pages() as pages:
                            if len(pages) != 51:
                                raise ScenarioFailure(f"{len(pages)} pages")
                else:
                    with File.open(path) as f:
                        f.initialize()
                        with f.get_indirect_object(1, 0) as obj:
                            obj.object_type  # noqa: B018

        run_threads(worker_count(), churn)


# ---- garbage collection and interpreter exit -------------------------------

@scenario(rounds=5)
def gc_without_close(ctx: Context) -> None:
    """Wrappers dropped without close() on many threads while another thread
    keeps forcing collections (destructor-driven releases, cycles included)."""
    data = ctx.pdf_bytes(50)
    for _ in range(ctx.rounds):
        stop = threading.Event()

        def collector() -> None:
            while not stop.is_set():
                gc.collect()

        thread = threading.Thread(target=collector)
        thread.start()
        try:
            def churn(index: int) -> None:
                for n in range(60):
                    doc = Document.open_bytes(data)
                    pages = doc.get_catalog().get_pages()
                    page = pages[n % len(pages)]
                    dictionary = DictionaryObject.create()
                    dictionary["Self"] = dictionary  # a cycle for the collector
                    del doc, pages, page, dictionary

            run_threads(worker_count(), churn)
        finally:
            stop.set()
            thread.join()


@scenario(rounds=1)
def shutdown_with_threads_in_native_calls(ctx: Context) -> None:
    """Return while daemon threads are inside native calls: the interpreter
    finalizes (running capsule destructors) under them. The runner checks the
    process still exits cleanly."""
    data = ctx.pdf_bytes(LARGE)
    started = threading.Barrier(worker_count() + 1)

    def busy() -> None:
        started.wait()
        while True:
            with Document.open_bytes(data) as doc:
                doc.save_bytes()

    for _ in range(worker_count()):
        threading.Thread(target=busy, daemon=True).start()
    started.wait()


# ---- shared helpers and error paths ----------------------------------------

@scenario(rounds=3)
def shared_signing_key(ctx: Context) -> None:
    """One key and one settings object sign on many threads at once."""
    data = ctx.pdf_bytes(5)
    with (
        PKCS12Key.create_from_file(str(SIGNING_KEY), SIGNING_KEY_PASSWORD) as key,
        key.to_signing_key() as signing_key,
        DocumentSignatureSettings.create() as settings,
    ):
        settings.digest = MessageDigestAlgorithm.SHA256
        settings.set_signing_key(signing_key)
        for _ in range(ctx.rounds):
            def sign(index: int) -> None:
                for _ in range(5):
                    with (
                        Document.open_bytes(data) as doc,
                        InputOutputStream.create_from_memory() as stream,
                    ):
                        with File.create_stream(stream, "signed") as destination:
                            doc.sign(destination, settings)
                        stream.input_position = 0
                        with stream.read_buffer(1 << 20) as signed:
                            with Document.open_bytes(signed.data) as reopened:
                                reopened.get_catalog().close()

            run_threads(worker_count(), sign)


@scenario(rounds=300)
def close_file_during_failing_calls(ctx: Context) -> None:
    """Calls that fail natively (missing objects) race close(): the failure
    must surface as PdfError, never as a crash or another thread's error."""
    path = ctx.pdf(50)

    def open_file() -> File:
        f = File.open(path)
        f.initialize()
        return f

    def use(f: File) -> None:
        try:
            f.get_indirect_object(10_000 + ctx.rng.randint(0, 1000), 0).close()
        except PdfError as exc:
            if not isinstance(exc.error_code, int):
                raise ScenarioFailure("PdfError without a code") from exc
            ctx.outcomes["expected PdfError"] += 1

    close_during_use(ctx, open_file, use)


@scenario(rounds=5)
def logging_reconfigured_under_load(ctx: Context) -> None:
    """Change the native log severity and pattern while other threads produce
    logs into a rotating file. (The file sink is set once: the library refuses
    a second Logging_SetRotatingFileLogger in a process.)"""
    path = ctx.pdf(200)
    Logging.set_rotating_file(str(ctx.path("native.log")), 64 * 1024, 2)
    try:
        for _ in range(ctx.rounds):
            stop = threading.Event()

            def work(index: int) -> None:
                if index == 0:
                    try:
                        for n in range(200):
                            debug = n % 2 == 1
                            Logging.set_severity(LoggingSeverity.DEBUG if debug else LoggingSeverity.ERROR)
                            Logging.set_pattern("%v" if debug else "[%l] %v")
                    finally:
                        stop.set()
                    return
                while not stop.is_set():
                    with Document.open(path) as doc, doc.get_catalog() as catalog:
                        with catalog.get_pages() as pages:
                            len(pages)

            run_threads(worker_count(), work)
    finally:
        Logging.set_severity(LoggingSeverity.ERROR)
        Logging.shutdown()  # closes the log file, so the scratch directory can go

