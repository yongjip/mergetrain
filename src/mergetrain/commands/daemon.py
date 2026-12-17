"""Single-repository daemon command."""

from __future__ import annotations

import argparse
import sys

from ..cli_support import _preflight_config, config_from_args, say_now
from ..config import MergetrainConfig
from ..daemon import daemon_loop
from ..deploy_plan import deploy_destination_sha, deploy_execution_policy_sha
from ..errors import QueueError
from ..git_runner import GitRunner
from ..lookahead import Lookahead
from ..models import Job
from ..persistence.leases import default_owner


def _once_exit_code(outcome: str) -> int:
    """The exit status of a one-shot tick, all that a scheduler sees of it.

    As for the other execution verbs, 1 is a tick that failed or ran work that
    did not ship: an error, a pause for reconcile, or jobs that did not all
    land (or validate). A tick with nothing to do, or waiting for approval of
    a validated train, succeeded; so did a landing whose verification needs
    attention, which ``status`` reports.
    """

    if outcome in {"idle", "validation_paused"} or outcome.startswith(
        ("landed:", "unverified:", "processed:", "validated:", "validation_processed:")
    ):
        return 0
    return 1


def cmd_daemon(args: argparse.Namespace) -> int:
    from ..notify import configured_notifier, repo_notify_state_path

    config = config_from_args(args)
    # An unattended daemon is the most dangerous place to ship against a config
    # this binary cannot honor (too new) or against guessed defaults (absent).
    # Reject both before the loop can claim and deploy a single auto job (#84,
    # defect 6).
    _preflight_config(config)
    if args.validate_only and args.notify:
        raise QueueError("daemon --validate-only cannot be combined with --notify")
    if args.notify and not config.notify.webhook_url:
        print(
            "mergetrain warning: --notify requested but notify.webhook_url is not "
            "configured; no headless notification backend is active",
            file=sys.stderr,
        )
    owner = default_owner()
    approval_snapshot: list[MergetrainConfig] = []

    def current_config() -> MergetrainConfig:
        latest = config_from_args(args)
        _preflight_config(latest)
        return latest

    def current_destination_sha() -> str:
        latest = current_config()
        approval_snapshot[:] = [latest]
        return deploy_destination_sha(latest)

    def current_execution_policy_sha() -> str:
        latest = approval_snapshot[0] if approval_snapshot else current_config()
        return deploy_execution_policy_sha(latest)

    def current_processing() -> str:
        if args.validate_only or not approval_snapshot:
            approval_snapshot[:] = [current_config()]
        return approval_snapshot[0].queue.processing

    ahead = Lookahead() if not args.once and not args.validate_only else None

    def process_batch(conn, jobs: list[Job]) -> object:  # type: ignore[no-untyped-def]
        # Run the config the claim just compared with each job's approval. A
        # reload could read a file edited after the claim, and the runner's
        # own checks reload the file too, so they would never see the policy
        # it actually runs. Validate-only mode compares no approval.
        latest = approval_snapshot.pop() if approval_snapshot else current_config()
        runner = GitRunner(latest, lookahead=ahead) if latest.queue.lookahead else GitRunner(latest)
        landed = False
        try:
            results = runner.process_batch(
                conn,
                jobs,
                deploy=not args.validate_only,
                keep_worktree=args.keep_worktree,
                owner=owner,
                ttl_minutes=config.queue.lock_ttl_minutes,
            )
            if ahead and latest.queue.lookahead:
                landed = len(results) == 1 and results[0].status == "deployed"
            return results
        finally:
            if ahead and not landed:
                ahead.discard()

    try:
        outcome = daemon_loop(
            db_path=str(config.state.db),
            process_batch=process_batch,
            owner=owner,
            interval_seconds=args.interval or config.queue.daemon_interval_seconds,
            lock_ttl_minutes=config.queue.lock_ttl_minutes,
            once=args.once,
            say=say_now,
            notifier=configured_notifier(config.notify) if args.notify else None,
            notification_name=config.project.name,
            notification_path=str(config.repo),
            notification_transitions=config.notify.transitions,
            notification_state_path=repo_notify_state_path(config.state.db),
            validate_only=args.validate_only,
            processing=current_processing,
            approval_destination_sha=(
                "" if args.validate_only else current_destination_sha
            ),
            approval_execution_policy_sha=(
                ""
                if args.validate_only
                else current_execution_policy_sha
            ),
        )
    finally:
        if ahead:
            ahead.close()
    return _once_exit_code(outcome) if args.once else 0
