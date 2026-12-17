"""One speculative successor for the ordered auto daemon. Never claims or pushes."""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from pathlib import Path
from typing import IO

from .command_runner import command_limits, run_command
from .config import GitConfig, MergetrainConfig
from .errors import CancellationRequested, MergeBlocked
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
) -> Job:
    def pulse() -> None:
        if stop.is_set():
            raise CancellationRequested("lookahead discarded")

    pinned = _PredictedBase(
        config.git.remote, config.git.integration_branch, config.git.push_refs, base
    )
    gates = GateRunner(replace(config, git=pinned))
    trees = WorktreeManager(config, gates)
    tree = trees.process_worktree_path()
    with path.open("x", encoding="utf-8") as log:
        try:
            pulse()
            if git_rev_parse(config.repo, f"refs/heads/{job.branch}") != job.head_sha:
                raise MergeBlocked("lookahead branch moved")
            run_command(
                ["git", "worktree", "add", "--detach", str(tree), base],
                cwd=config.repo,
                log=log,
                pulse=pulse,
                **command_limits(config),
            )
            run_command(
                ["git", "merge", "--no-edit", job.head_sha],
                cwd=tree,
                log=log,
                pulse=pulse,
                **command_limits(config),
            )
            sha = git_rev_parse(tree, "HEAD")
            if not git_worktree_clean(tree):
                raise MergeBlocked("dirty lookahead merge")
            assembled.set_result(sha)
            gates.run_gates(worktree=tree, log=log, pulse=pulse, base_ref=base, head_ref=sha)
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
                validated_at=utc_now(),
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


class Lookahead:
    """Keep evidence in memory only. Restarting loses an optimization, never queue state."""

    def __init__(self) -> None:
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="lookahead")
        self.future: Future[Job] | None = None
        self.stop = threading.Event()
        self.key: tuple[object, ...] = ()
        self.path = Path()
        self.assembled: Future[str] = Future()

    @staticmethod
    def _key(job: Job, base: str) -> tuple[object, ...]:
        return (
            job.id,
            job.branch,
            job.head_sha,
            job.approval_destination_sha,
            job.approval_execution_policy_sha,
            base,
        )

    def discard(self) -> None:
        self.stop.set()
        if self.future:
            self.future.cancel()
        self.future = None

    def close(self) -> None:
        self.discard()
        self.pool.shutdown(wait=True)

    def schedule(
        self, config: MergetrainConfig, head: Job, following: Job | None, base: str, log: IO[str]
    ) -> None:
        if (
            not following
            or following.status != "queued"
            or not following.head_sha
            or not following.auto_deploy
            or following.cancel_requested_at
            or following.approval_execution_policy_sha != head.approval_execution_policy_sha
            or following.approval_destination_sha != head.approval_destination_sha
        ):
            self.discard()
            return
        key = self._key(following, base)
        if self.future and self.key == key:
            return
        self.discard()
        self.stop = threading.Event()
        self.key = key
        self.path = config.state.logs / f"lookahead-{following.id}-{uuid.uuid4().hex}.log"
        log.write(f"Validating ordered successor {following.id} on {base}: {self.path.name}\n")
        log.flush()
        self.assembled = Future()
        self.future = self.pool.submit(
            _validate, config, following, base, self.stop, self.path, self.assembled
        )

    def take(
        self,
        job: Job,
        base: str,
        pulse: Callable[[], None],
        log: IO[str],
        offer: Callable[[str], None],
    ) -> Job | None:
        future = self.future
        if not future or self.key != self._key(job, base):
            self.discard()
            return None
        # Once the successor becomes the claimed head, its worker can still be
        # busy. Free the speculative slot for the following position.
        self.future = None
        stop, assembled = self.stop, self.assembled
        self.stop = threading.Event()
        try:
            log.write(f"Checking lookahead for job {job.id}: {self.path.name}\n")
            while not wait([future], timeout=1).done:
                pulse()
                if assembled.done():
                    offer(assembled.result())
            if future.exception() is not None:
                log.write("Lookahead was inconclusive. Running normal validation.\n")
                self.discard()
                return None
            return future.result()
        finally:
            stop.set()
