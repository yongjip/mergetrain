"""Bounded speculative successors for the ordered auto daemon. Never claims or pushes."""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from pathlib import Path
from typing import IO

from .budget import GateBudget
from .candidate import validate_candidate
from .config import GitConfig, MergetrainConfig
from .errors import CancellationRequested, MergeBlocked
from .gate_cache import GateCache
from .gate_runner import GateRunner
from .git_ops import git_rev_parse, git_worktree_clean
from .models import Job
from .persistence.transactions import utc_now
from .validation_reuse import ValidationReuse
from .worktree_manager import WorktreeManager


@dataclass(frozen=True, slots=True)
class _PredictedBase(GitConfig):
    """The predecessor hasn't landed yet. Never move shared remote-tracking refs."""

    sha: str = ""

    @property
    def integration_ref(self) -> str:
        return self.sha

    @property
    def integration_tracking_ref(self) -> str:
        return self.sha


def _validate(
    config: MergetrainConfig,
    job: Job,
    base: str,
    stop: threading.Event,
    path: Path,
    assembled: Future[str],
    cache: GateCache,
    budget: GateBudget,
) -> Job:
    def pulse() -> None:
        if stop.is_set():
            raise CancellationRequested("lookahead discarded")

    pinned = _PredictedBase(
        config.git.remote, config.git.integration_branch, config.git.push_refs, base
    )
    gates = GateRunner(replace(config, git=pinned), budget)
    trees = WorktreeManager(config, gates)
    tree = trees.process_worktree_path()
    with path.open("x", encoding="utf-8") as log:
        try:
            pulse()
            if git_rev_parse(config.repo, f"refs/heads/{job.branch}") != job.head_sha:
                raise MergeBlocked("lookahead branch moved")
            trees.add_detached(tree, base, log, pulse)
            if trees.merge(tree, job.head_sha, log, pulse).returncode:
                raise MergeBlocked("lookahead merge failed")
            sha = git_rev_parse(tree, "HEAD")
            if not git_worktree_clean(tree):
                raise MergeBlocked("dirty lookahead merge")
            assembled.set_result(sha)
            oldest = validate_candidate(
                config,
                gates,
                worktree=tree,
                head=sha,
                base=base,
                log=log,
                pulse=pulse,
                cache=cache,
                policy=job.approval_execution_policy_sha,
                destination=job.approval_destination_sha,
            )
            train = uuid.uuid4().hex
            identity = ValidationReuse(config, gates).identity_fields(
                jobs=[job],
                train_id=train,
                validated_heads={job.id: job.head_sha},
                validation_sha=sha,
                worktree=tree,
                log=log,
                pulse=pulse,
            )
            if git_rev_parse(tree, "HEAD") != sha or not git_worktree_clean(tree):
                raise MergeBlocked("lookahead gates changed the candidate")
            return replace(
                job,
                validation_sha=sha,
                validated_at=oldest or utc_now(),
                validation_base_sha=base,
                validated_head_sha=job.head_sha,
                train_id=train,
                train_size=1,
                validation_tree_sha=identity["validation_tree_sha"],
                validation_gate_policy_sha=identity["validation_gate_policy_sha"],
                validation_environment_sha=identity["validation_environment_sha"],
                validation_train_sha=identity["validation_train_sha"],
            )
        finally:
            trees.cleanup(tree, log=log, keep_worktree=False)


@dataclass(slots=True)
class _Slot:
    job: Job
    base: str
    stop: threading.Event
    path: Path
    assembled: Future[str]
    future: Future[Job]

    def matches(self, job: Job, base: str) -> bool:
        return (
            self.base == base
            and self.job.id == job.id
            and self.job.branch == job.branch
            and self.job.head_sha == job.head_sha
            and self.job.approval_destination_sha == job.approval_destination_sha
            and self.job.approval_execution_policy_sha == job.approval_execution_policy_sha
        )


class Lookahead:
    """Only the daemon thread mutates slots. Each base is its predecessor's exact HEAD."""

    def __init__(self) -> None:
        self.cache = GateCache()
        self.budget = GateBudget()
        self.pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="lookahead")
        self.slots: list[_Slot] = []

    def discard(self, start: int = 0) -> None:
        for slot in self.slots[start:]:
            slot.stop.set()
            slot.future.cancel()
        del self.slots[start:]

    def close(self) -> None:
        self.discard()
        self.pool.shutdown(wait=True)

    def schedule(
        self, config: MergetrainConfig, head: Job, following: list[Job], base: str, log: IO[str]
    ) -> None:
        keep = 0
        for index, job in enumerate(following[: config.queue.validation_slots - 1]):
            if (
                job.status != "queued"
                or not job.head_sha
                or not job.auto_deploy
                or job.cancel_requested_at
                or job.approval_execution_policy_sha != head.approval_execution_policy_sha
                or job.approval_destination_sha != head.approval_destination_sha
            ):
                break
            if index >= len(self.slots) or not self.slots[index].matches(job, base):
                self.discard(index)
                stop = threading.Event()
                path = config.state.logs / f"lookahead-{job.id}-{uuid.uuid4().hex}.log"
                log.write(f"Validating ordered successor {job.id} on {base}: {path.name}\n")
                log.flush()
                assembled: Future[str] = Future()
                future = self.pool.submit(
                    _validate, config, job, base, stop, path, assembled, self.cache, self.budget
                )
                self.slots.append(_Slot(job, base, stop, path, assembled, future))
            slot = self.slots[index]
            keep += 1
            if not slot.assembled.done() or (slot.future.done() and slot.future.exception()):
                break
            base = slot.assembled.result()
        self.discard(keep)

    def take(
        self,
        job: Job,
        base: str,
        pulse: Callable[[], None],
        log: IO[str],
        offer: Callable[[str], None],
    ) -> Job | None:
        if not self.slots or not self.slots[0].matches(job, base):
            self.discard()
            return None
        slot = self.slots.pop(0)
        try:
            log.write(f"Checking lookahead for job {job.id}: {slot.path.name}\n")
            while not wait([slot.future], timeout=1).done:
                pulse()
                if slot.assembled.done():
                    offer(slot.assembled.result())
            if slot.future.exception() is not None:
                log.write("Lookahead was inconclusive. Running normal validation.\n")
                self.discard()
                return None
            return slot.future.result()
        finally:
            slot.stop.set()
