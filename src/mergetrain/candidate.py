"""Run the same candidate checks for the queue head and its predicted successor."""

from __future__ import annotations

from pathlib import Path
from typing import IO

from .atomic_push import AtomicPush
from .command_runner import Pulse
from .config import MergetrainConfig
from .errors import MergeBlocked
from .gate_cache import GateCache, input_identity
from .gate_runner import GateProgress, GateRunner
from .persistence.transactions import utc_now
from .reuse import validation_age_minutes


def validate_candidate(
    config: MergetrainConfig,
    gates: GateRunner,
    *,
    worktree: Path,
    head: str,
    base: str,
    log: IO[str],
    pulse: Pulse,
    cache: GateCache | None,
    policy: str,
    destination: str,
    on_gate: GateProgress | None = None,
    restored: bool = False,
) -> str:
    """Return the oldest reused timestamp so reuse never renews expired evidence."""
    guard = AtomicPush(config)
    if restored:
        gates.run_reused_gates(
            worktree=worktree,
            validation_sha=head,
            base_ref=base,
            log=log,
            pulse=pulse,
            on_gate=on_gate,
        )
        guard.assert_tree_unchanged(worktree, head)
        return ""
    eligible = [g for g in gates.gates if g.cache_inputs and not g.always_rerun_on_deploy]
    if not (
        cache
        and eligible
        and policy
        and destination
        and config.queue.lookahead
        and config.deploy.reuse.enabled
        and config.deploy.reuse.fingerprints
    ):
        gates.run_gates(
            worktree=worktree,
            head_ref=head,
            base_ref=base,
            log=log,
            pulse=pulse,
            on_gate=on_gate,
        )
        guard.assert_tree_unchanged(worktree, head)
        return ""

    def fingerprint() -> str:
        return gates.environment_fingerprint(worktree=worktree, log=log, pulse=pulse)

    environment = fingerprint()
    guard.assert_tree_unchanged(worktree, head)
    keys = {}
    for gate in eligible:
        inputs = input_identity(config, gate, worktree, head, pulse)
        if inputs:
            keys[gate.name] = (destination, policy, environment, gate.name, inputs)
    minutes = config.deploy.reuse.max_age_minutes
    with cache.reserve(keys, minutes) as evidence:

        def report(name: str, state: str, index: int, total: int, detail: str) -> None:
            if state == "success" and name in keys:
                evidence.completed[name] = utc_now()
            if on_gate:
                on_gate(name, state, index, total, detail)

        gates.run_gates(
            worktree=worktree,
            head_ref=head,
            base_ref=base,
            log=log,
            pulse=pulse,
            on_gate=report,
            evidence=evidence,
        )
        if fingerprint() != environment:
            raise MergeBlocked("gate environment changed during validation")
        guard.assert_tree_unchanged(worktree, head)
        oldest = min(evidence.hits, default="")
        if oldest and validation_age_minutes(oldest) > minutes:
            raise MergeBlocked("cached gate expired during validation")
        return oldest
