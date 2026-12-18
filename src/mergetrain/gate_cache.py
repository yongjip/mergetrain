"""Daemon-local evidence for explicitly input-complete, side-effect-free checks."""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Iterator
from concurrent.futures import Future, wait
from contextlib import contextmanager
from pathlib import Path

from .command_runner import Pulse, command_limits, run_command
from .config import GateConfig, MergetrainConfig
from .errors import CancellationRequested
from .git_ops import git_tree_sha
from .reuse import validation_age_minutes

Key = tuple[str, str, str, str, str]


def input_identity(
    config: MergetrainConfig, gate: GateConfig, tree: Path, head: str, pulse: Pulse | None
) -> str:
    """Use Git object IDs and modes. Missing or unsupported inputs force execution."""
    if gate.cache_inputs == (".",):
        return git_tree_sha(tree, head)
    result = run_command(
        ["git", "--literal-pathspecs", "ls-tree", "-z", head, "--", *gate.cache_inputs],
        cwd=tree,
        check=False,
        pulse=pulse,
        **command_limits(config),
    )
    entries = result.stdout.split("\0")
    if result.returncode or entries.pop() or len(entries) != len(gate.cache_inputs):
        return ""
    found = set()
    for entry in entries:
        meta, _, name = entry.partition("\t")
        if not meta.startswith(("100644 ", "100755 ", "040000 ")):
            return ""
        found.add(name)
    return result.stdout if found == set(gate.cache_inputs) else ""


class GateCache:
    """Reserve a plan at once so concurrent plans can only wait on earlier plans."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.entries: OrderedDict[Key, Future[str]] = OrderedDict()

    @contextmanager
    def reserve(self, keys: dict[str, Key], minutes: int) -> Iterator[GateEvidence]:
        owned: dict[str, Future[str]] = {}
        prior: dict[str, Future[str]] = {}
        evidence = GateEvidence(prior, minutes)
        with self.lock:
            for name, key in keys.items():
                entry = self.entries.get(key)
                if entry and (
                    not entry.done() or validation_age_minutes(entry.result()) <= minutes
                ):
                    prior[name] = entry
                    self.entries.move_to_end(key)
                else:
                    self.entries[key] = owned[name] = Future()
        passed = False
        try:
            yield evidence
            passed = True
        finally:
            with self.lock:
                for name, future in owned.items():
                    stamp = evidence.completed.get(name, "") if passed else ""
                    future.set_result(stamp)
                    if not stamp:
                        del self.entries[keys[name]]
                for key in list(self.entries):
                    if len(self.entries) <= 128:
                        break
                    if self.entries[key].done():
                        del self.entries[key]


class GateEvidence:
    def __init__(self, prior: dict[str, Future[str]], minutes: int):
        self.prior = prior
        self.minutes = minutes
        self.completed: dict[str, str] = {}
        self.hits: list[str] = []

    def lookup(self, name: str, cancel: threading.Event) -> str:
        entry = self.prior.get(name)
        if entry is None:
            return ""
        while not wait([entry], timeout=0.1).done:
            if cancel.is_set():
                raise CancellationRequested("canceled waiting for matching gate")
        stamp = entry.result()
        return stamp if validation_age_minutes(stamp) <= self.minutes else ""
