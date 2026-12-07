"""Shared helpers for the stress scenarios: fixtures and the race loops."""
from __future__ import annotations

import os
import random
import threading
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVarTuple

from vanillapdf import Document, PageObject, Rectangle

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SIGNING_KEY = ASSETS / "test-signing-key.pfx"
SIGNING_KEY_PASSWORD = "test"


class ScenarioFailure(AssertionError):
    """A scenario observed a wrong result or an exception it does not allow."""


@dataclass
class Context:
    """What a scenario gets: its scale, a seeded RNG, and a scratch directory."""

    rounds: int
    rng: random.Random
    directory: Path
    outcomes: Counter[str] = field(default_factory=Counter[str])
    _fixtures: dict[str, Path] = field(default_factory=dict[str, Path])

    def path(self, name: str) -> Path:
        return self.directory / name

    def pdf(self, pages: int) -> Path:
        """A plain PDF with `pages` pages, created once per scenario run."""
        key = f"pdf-{pages}"
        if key not in self._fixtures:
            path = self.path(f"pages-{pages}.pdf")
            build_pdf(path, pages)
            self._fixtures[key] = path
        return self._fixtures[key]

    def pdf_bytes(self, pages: int) -> bytes:
        return self.pdf(pages).read_bytes()

    def pause(self, budget: float = 0.002) -> None:
        """Wait a random moment, so a close() lands at varying points of a call.

        The mix (no wait, a bare yield, or a short sleep) matters more than the
        exact values: it spreads the close over a call's whole duration.
        """
        choice = self.rng.random()
        if choice < 0.2:
            return
        if choice < 0.4:
            time.sleep(0)
            return
        time.sleep(self.rng.uniform(0, budget))


def build_pdf(path: Path, pages: int) -> None:
    with Document.create(path) as doc:
        tree = doc.get_catalog().get_pages()
        # Document.create adds a first page without a media box; give it one so
        # every page reads the same.
        with tree[0] as first, Rectangle.create() as box:
            box.upper_right_x = 612
            box.upper_right_y = 792
            first.media_box = box
        for _ in range(pages):
            page = PageObject.create_from_document(doc)
            with Rectangle.create() as box:
                box.upper_right_x = 612
                box.upper_right_y = 792
                page.media_box = box
            tree.append(page)
        doc.save(path)


def close_during_use(
    ctx: Context,
    open_fn: Callable[[], Any],
    use_fn: Callable[[Any], None],
    close_fn: Callable[[Any], None] = lambda obj: obj.close(),
    *,
    workers: int = 2,
    allowed: tuple[type[BaseException], ...] = (ValueError,),
    budget: float = 0.002,
) -> None:
    """Close an object while worker threads keep using it.

    Each round opens a fresh object, starts `workers` threads calling
    `use_fn(obj)` in a loop, closes it after a random pause, and joins them.
    A worker stops at its first exception: one of `allowed` is an expected
    outcome of losing the race (e.g. ValueError once the object is closed);
    anything else fails the scenario. Survival without a crash is the main
    check - the runner treats a crash or hang of the process as failure.
    """
    unexpected: list[str] = []
    lock = threading.Lock()

    def record(outcome: str) -> None:
        with lock:
            ctx.outcomes[outcome] += 1

    for _ in range(ctx.rounds):
        obj = open_fn()
        ready = threading.Barrier(workers + 1)

        def work(obj: Any = obj, ready: threading.Barrier = ready) -> None:
            ready.wait()
            calls = 0
            while True:
                try:
                    use_fn(obj)
                    calls += 1
                except allowed as exc:
                    progress = "some" if calls else "no"
                    record(f"stopped by {type(exc).__name__} after {progress} calls")
                    return
                except BaseException as exc:  # noqa: BLE001 - every surprise is a finding
                    with lock:
                        unexpected.append(f"{type(exc).__name__}: {exc}")
                    return

        threads = [threading.Thread(target=work) for _ in range(workers)]
        for thread in threads:
            thread.start()
        ready.wait()
        ctx.pause(budget)
        close_fn(obj)
        for thread in threads:
            thread.join()

    if unexpected:
        raise ScenarioFailure(f"{len(unexpected)} unexpected exception(s); first: {unexpected[0]}")


Ts = TypeVarTuple("Ts")


def run_threads(count: int, target: Callable[[int, *Ts], None], *args: *Ts) -> None:
    """Run `target(index, *args)` on `count` threads released together;
    re-raise the first exception any of them hit."""
    ready = threading.Barrier(count)
    errors: list[BaseException] = []

    def run(index: int) -> None:
        ready.wait()
        try:
            target(index, *args)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    if errors:
        first = errors[0]
        raise ScenarioFailure(f"{len(errors)} thread(s) failed; first: {first!r}") from first


def worker_count() -> int:
    """Enough threads to oversubscribe the machine a little."""
    return max(4, min(16, (os.cpu_count() or 4) * 2))
