"""Weighted admission for checks sharing one daemon, across candidate worktrees."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from .config import GateConfig, GateParallelismConfig
from .errors import CancellationRequested


class GateBudget:
    def __init__(self) -> None:
        self.changed = threading.Condition()
        self.workers = 0
        self.memory_mb = 0

    @contextmanager
    def admit(
        self, gate: GateConfig, limits: GateParallelismConfig, cancel: threading.Event
    ) -> Iterator[None]:
        with self.changed:
            while True:
                if cancel.is_set():
                    raise CancellationRequested("gate canceled while waiting for resources")
                if (
                    not limits.total_workers or self.workers + gate.workers <= limits.total_workers
                ) and (not limits.memory_mb or self.memory_mb + gate.memory_mb <= limits.memory_mb):
                    self.workers += gate.workers
                    self.memory_mb += gate.memory_mb
                    break
                self.changed.wait(0.1)
        try:
            yield
        finally:
            with self.changed:
                self.workers -= gate.workers
                self.memory_mb -= gate.memory_mb
                self.changed.notify_all()
