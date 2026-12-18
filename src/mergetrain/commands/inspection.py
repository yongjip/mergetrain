"""Read-only inspection and observability commands."""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .. import __version__
from ..cli_support import (
    _dump_jsonl,
    _job_result_line,
    config_from_args,
    dump_json,
)
from ..config import (
    MergetrainConfig,
    gate_policy_warnings,
    is_redundant_builtin_diff_check,
)
from ..contract import CONTRACT_VERSION
from ..errors import QueueError, redact_secrets
from ..git_ops import (
    find_worktree_gc_candidates,
    git_common_dir,
    git_current_branch,
    git_output_or_empty,
    git_ref_exists,
    git_remote_exists,
    git_remote_url,
    git_repo_root,
    git_worktree_clean,
)
from ..models import Job
from ..observability import (
    active_estimate,
    event_record,
    heartbeat_record,
    history_payload,
    inspect_job_payload,
    normalize_since,
    stats_payload,
    stream_terminal,
)
from ..persistence.connection import connect
from ..persistence.events import list_run_events
from ..persistence.jobs import (
    COUNT_KEYS,
    counts,
    get_job,
    list_attention_jobs,
    list_jobs,
    list_jobs_fifo,
    list_train_jobs,
    ordered_head,
    validated_train_summaries,
)
from ..persistence.leases import get_lock
from ..persistence.transactions import read_snapshot
from ..snapshot import (
    attention_reason_code,
    claim_is_stranded,
    plan_next_action,
    public_reason,
)


def _validated_trains_with_integration_state(
    config: MergetrainConfig,
    trains: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Annotate validated trains without changing their deploy eligibility."""

    if not trains:
        return []
    current_sha = (
        git_output_or_empty(
            ["rev-parse", "--verify", f"{config.git.integration_tracking_ref}^{{commit}}"],
            cwd=config.repo,
        )
        if config.repo.is_dir()
        else ""
    )
    annotated: list[dict[str, Any]] = []
    for train in trains:
        validation_base_sha = str(train.get("validation_base_sha") or "")
        comparable = bool(current_sha and validation_base_sha)
        annotated.append(
            {
                **train,
                "current_integration_sha": current_sha or None,
                "integration_changed_since_validation": (
                    current_sha != validation_base_sha if comparable else None
                ),
            }
        )
    return annotated


def _job_display_state(job: Job, *, stranded: bool = False) -> str:
    if job.status == "queued":
        return "waiting"
    if job.status == "in_progress":
        # Claimed work with no live runner is not running; it needs recovery.
        return "attention" if stranded else "running"
    if job.status == "validated":
        return "ready"
    if job.status in {"blocked", "failed", "needs_reconcile"} or (
        job.status == "deployed" and job.verify_status in {"failed", "unknown"}
    ):
        return "attention"
    return "done"


def _job_summary(
    job: Job,
    *,
    stranded: bool = False,
) -> dict[str, Any]:
    state = _job_display_state(job, stranded=stranded)
    outcome = job.status if state == "done" else None
    reason: str | None = None
    reason_code: str | None = None
    reason_truncated = False
    if state == "attention" and job.status == "in_progress":
        reason_code = "stranded_claim"
        reason = "claimed by a runner that is no longer running"
    elif state == "attention":
        reason_code = attention_reason_code(job)
        reason, reason_truncated = public_reason(job)
    return {
        "id": job.id,
        "queue_order": job.queue_order or job.id,
        "task": job.task,
        "branch": job.branch,
        "state": state,
        "reason_code": reason_code,
        "reason": reason,
        "reason_truncated": reason_truncated,
        "outcome": outcome,
        "updated_at": job.finished_at or job.started_at or job.requested_at,
    }


def _grouped_counts(raw: dict[str, int], *, stranded: bool = False) -> dict[str, int]:
    verify_unknown = raw.get("deployed_verify_unknown", 0)
    verify_failed = raw.get("deployed_verify_failed", 0)
    verify_attention = verify_unknown + verify_failed
    in_progress = raw.get("in_progress", 0)
    return {
        "waiting": raw.get("queued", 0),
        "running": 0 if stranded else in_progress,
        "ready": raw.get("validated", 0),
        "attention": (
            raw.get("blocked", 0)
            + raw.get("failed", 0)
            + raw.get("needs_reconcile", 0)
            + verify_attention
            + (in_progress if stranded else 0)
        ),
        "done": max(
            0,
            raw.get("deployed", 0) + raw.get("canceled", 0) - verify_attention,
        ),
    }


def _system_state(grouped: dict[str, int]) -> str:
    for state in ("attention", "running", "ready", "waiting"):
        if grouped[state]:
            return state
    return "idle"


def _state_summary(state: str, grouped: dict[str, int]) -> str:
    if state == "attention":
        return f"{grouped['attention']} job(s) need attention"
    if state == "running":
        return f"{grouped['running']} job(s) are running"
    if state == "ready":
        return f"{grouped['ready']} job(s) are ready to deploy"
    if state == "waiting":
        return f"{grouped['waiting']} job(s) are waiting for validation"
    return "No active work; enqueue a clean task branch when ready"


def _diagnostic_config(config: MergetrainConfig) -> dict[str, Any]:
    """The configuration, its commands masked the way event templates are."""

    data = config.to_dict()
    for command in (
        *data["gates"],
        *data["deploy"]["verify"],
        *data["deploy"]["reuse"]["fingerprints"],
    ):
        command["run"] = redact_secrets(command["run"])
    return data


def _diagnostics(
    config: MergetrainConfig,
    *,
    lock,
    raw_counts: dict[str, int],
    validated_trains: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    from ..runtime import runtime_provenance

    repo_root = git_repo_root(config.repo) if config.repo.is_dir() else ""
    remote_url = (
        redact_secrets(git_remote_url(config.repo, config.git.remote)) if repo_root else ""
    )
    config_drift = _config_drift(config, repo_root=repo_root)
    return {
        "version": __version__,
        "runtime": runtime_provenance(),
        "config": _diagnostic_config(config),
        "config_exists": config.config_exists,
        "db": str(config.state.db),
        "state": {
            "logs": str(config.state.logs),
            "worktree_root": str(config.state.worktree_root),
            "validation_workspace": {
                "mode": config.state.validation_workspace.mode,
                "path": str(config.validation_worktree_path),
                "exists": config.validation_worktree_path.exists(),
                "cache_key": config.state.validation_workspace.cache_key,
                "cache_paths": list(config.state.validation_workspace.cache_paths),
                "initialized": config.validation_workspace_marker.is_file(),
            },
        },
        "git": {
            "repo_root": repo_root,
            "current_branch": git_current_branch(config.repo) if repo_root else "",
            "worktree_clean": git_worktree_clean(config.repo) if repo_root else False,
            "remote_url": remote_url,
            "remote_exists": bool(repo_root)
            and (bool(remote_url) or git_remote_exists(config.repo, config.git.remote)),
            "integration_ref": config.git.integration_ref,
            "integration_ref_exists": git_ref_exists(
                config.repo, config.git.integration_tracking_ref
            )
            if repo_root
            else False,
        },
        "config_drift": config_drift,
        "recommendations": _doctor_recommendations(config, config_drift, validated_trains),
        "lock": lock.to_dict() if lock else None,
        "raw_counts": raw_counts,
        "validated_trains": list(validated_trains),
        "gc": {
            "worktree_candidates": find_worktree_gc_candidates(
                config,
                protect=[lock.live_worktree] if lock and lock.live_worktree else [],
            )
        },
    }


def cmd_status(args: argparse.Namespace) -> int:
    if args.limit < 1:
        raise QueueError("--limit must be 1 or greater")
    config = config_from_args(args)
    lock = None
    validated_trains: list[dict[str, Any]] = []
    count_data = dict.fromkeys(COUNT_KEYS, 0)
    recent_jobs: list[Job] = []
    estimate = None
    decision_jobs: list[Job] = []
    head = None
    if config.state.db.is_file():
        conn = connect(config.state.db, read_only=True)
        try:
            with read_snapshot(conn):
                lock = get_lock(conn)
                raw_validated_trains = validated_train_summaries(conn)
                count_data = counts(conn)
                recent_jobs = list_jobs(conn, limit=args.limit)
                decision_jobs = list_attention_jobs(conn)
                if count_data.get("in_progress"):
                    active = list_jobs_fifo(conn, status="in_progress")
                    if active:
                        estimate = active_estimate(list_run_events(conn, limit=200), active[0].claim_token)
                head = ordered_head(conn) if config.queue.processing == "ordered" else None
            validated_trains = _validated_trains_with_integration_state(
                config,
                raw_validated_trains,
            )
        finally:
            conn.close()

    stranded = claim_is_stranded(
        lock.to_dict() if lock else None, count_data.get("in_progress", 0)
    )
    attention_jobs = [
        job
        for job in decision_jobs
        if _job_display_state(job, stranded=stranded) == "attention"
    ]
    grouped = _grouped_counts(count_data, stranded=stranded)
    system_state = _system_state(grouped)
    repo_root = git_repo_root(config.repo) if config.repo.is_dir() else ""
    remote_ready = bool(repo_root) and git_remote_exists(config.repo, config.git.remote)
    integration_ref_ready = bool(repo_root) and git_ref_exists(
        config.repo, config.git.integration_tracking_ref
    )
    plan = plan_next_action(
        {
            "lock": lock.to_dict() if lock else None,
            "counts": count_data,
            "validated_trains": validated_trains,
            "gc": {"worktree_candidates": []},
            "config_exists": config.config_exists,
            "repo_ready": bool(repo_root),
            "remote_ready": remote_ready,
            "integration_ref_ready": integration_ref_ready,
            "remote_name": config.git.remote,
        },
        config_version=config.config_version,
        attention_jobs=attention_jobs,
        ordered_job=head,
    )
    if not config.config_exists:
        health = "unconfigured"
    elif not repo_root or not remote_ready or not integration_ref_ready:
        health = "degraded"
    else:
        health = "healthy"
    warnings = gate_policy_warnings(config) if config.config_exists else []
    payload: dict[str, Any] = {
        "ok": True,
        "health": health,
        # The discriminator between "right repo, empty queue" and "wrong repo":
        # consumers cannot tell them apart from counts alone.
        "repo": str(config.repo),
        "state": system_state,
        "summary": _state_summary(system_state, grouped),
        "next_action": plan.to_dict(),
        "warnings": warnings,
        "counts": grouped,
        "attention_jobs": [_job_summary(job, stranded=stranded) for job in attention_jobs],
        "recent_jobs": [_job_summary(job, stranded=stranded) for job in recent_jobs],
    }
    if estimate and not stranded:
        payload["active_run_estimate"] = estimate
    if args.diagnose:
        payload["diagnostics"] = _diagnostics(
            config,
            lock=lock,
            raw_counts=count_data,
            validated_trains=validated_trains,
        )
    if args.json:
        dump_json(payload)
    else:
        print(f"health: {payload['health']}")
        print(f"{payload['state'].upper()}: {payload['summary']}")
        if estimate and not stranded:
            remaining = estimate["remaining_seconds"]
            timing = f"about {remaining}s left" if remaining is not None else "past median"
            print(f"current {estimate['mode']}: {timing} ({estimate['samples']} recent runs)")
            longest = estimate["longest_active_gate"]
            if longest:
                print(f"longest active gate: {longest['name']} ({longest['elapsed_seconds']}s)")
        action = payload["next_action"]
        if action["command"]:
            print(f"next: {action['command']}")
        else:
            print(f"next: {action['code'].replace('_', ' ')}")
        if action["requires_approval"] != "none":
            print(f"approval: {action['requires_approval']}")
        for warning in payload["warnings"]:
            print(f"warning {warning['code']}: {warning['summary']}")
        for job in payload["attention_jobs"]:
            print(f"attention #{job['id']} {job['task']}: {job['reason']}")
        if args.diagnose:
            diagnostics = payload["diagnostics"]
            print(f"runtime: {diagnostics['runtime']['install_mode']} · {diagnostics['version']}")
            print(f"config: {diagnostics['config']['config_path']}")
            print(f"git repo: {diagnostics['git']['repo_root'] or 'not found'}")
            for recommendation in diagnostics["recommendations"]:
                print(f"warning {recommendation['code']}: {recommendation['summary']}")
    return 0


def _resolve_event_scope(conn, args: argparse.Namespace):
    if args.job_id is not None:
        jobs = [get_job(conn, args.job_id)]
        event_job_ids: list[int] | None = [args.job_id]
    elif args.train_id:
        jobs = list_train_jobs(conn, args.train_id)
        if not jobs:
            raise QueueError(f"train not found: {args.train_id}")
        event_job_ids = [job.id for job in jobs]
    else:
        jobs = list_jobs(conn, limit=200)
        event_job_ids = None
    return jobs, event_job_ids


def _event_scope(conn, args: argparse.Namespace, after_id: int | None, event_job_ids):
    events = list_run_events(
        conn,
        limit=args.limit,
        after_id=after_id,
        job_ids=event_job_ids,
    )
    latest = events[-1] if events else None
    if latest is None and args.follow:
        recent = list_run_events(conn, limit=1, job_ids=event_job_ids)
        latest = recent[-1] if recent else None
    return events, latest, get_lock(conn)


def _print_event_record(payload: dict[str, Any], *, jsonl: bool) -> None:
    if jsonl:
        _dump_jsonl(payload)
        return
    if payload["type"] == "event":
        gate = payload.get("gate")
        gate_text = f" gate={gate['index']}/{gate['total']}:{gate['name']}" if gate else ""
        job_text = f" job={payload['job_id']}" if payload.get("job_id") else ""
        print(
            f"#{payload['id']} {payload['created_at']} "
            f"{payload['phase']}/{payload['state']}{job_text}{gate_text} "
            f"{payload['message']}",
            flush=True,
        )
    elif payload["type"] == "heartbeat":
        print(
            f"heartbeat {payload['heartbeat_at']} {payload['phase']} "
            f"elapsed={payload['elapsed_seconds']}s",
            flush=True,
        )
    else:
        print(f"stream ended: {payload['reason']}", flush=True)


def cmd_events(args: argparse.Namespace) -> int:
    if args.jsonl:
        # A stream header on every connect (including an --after resume, which
        # is a fresh and possibly different-binary process) lets a long-lived
        # consumer re-confirm the contract. It carries no event id, so id-based
        # resume dedupe is unaffected; consumers dispatch JSONL frames on `type`.
        # It comes before the option checks and the config load, so the
        # stream_end of their errors also follows a contract_version.
        _dump_jsonl(
            {
                "type": "stream_start",
                "contract_version": CONTRACT_VERSION,
                "after_event_id": max(0, int(args.after or 0)),
            }
        )
    if args.after is not None and args.after < 0:
        raise QueueError("--after must be zero or greater")
    if not 1 <= args.limit <= 200:
        raise QueueError("--limit must be between 1 and 200")
    if not 0.05 <= args.poll_interval <= 60:
        raise QueueError("--poll-interval must be between 0.05 and 60 seconds")
    config = config_from_args(args)
    conn = None
    cursor = args.after
    last_heartbeat = ""
    scoped = args.job_id is not None or bool(args.train_id)
    terminal_seen = False
    try:
        conn = connect(config.state.db, read_only=True)
        jobs, event_job_ids = _resolve_event_scope(conn, args)
        while True:
            if scoped:
                # The ID scope is immutable for the stream, while job state is
                # refreshed so terminal transitions are still observed.
                jobs = [get_job(conn, job_id) for job_id in event_job_ids or []]
            events, latest, lock = _event_scope(conn, args, cursor, event_job_ids)
            if not scoped:
                # An operator-wide stream follows whatever runs now, so read
                # the jobs these events name, and those in progress, fresh on
                # every poll; rows kept from an earlier poll go stale.
                named = dict.fromkeys(
                    event.job_id for event in events if event.job_id is not None
                )
                jobs = [get_job(conn, job_id) for job_id in named]
                jobs.extend(
                    job
                    for job in list_jobs_fifo(conn, status="in_progress")
                    if job.id not in named
                )
            for event in events:
                payload = event_record(event, jobs, lock)
                _print_event_record(payload, jsonl=args.jsonl)
                cursor = event.id

            if args.follow and lock and lock.heartbeat_at != last_heartbeat:
                running_tokens = {
                    job.claim_token
                    for job in jobs
                    if job.status == "in_progress" and job.claim_token
                }
                if lock.token in running_tokens:
                    payload = heartbeat_record(
                        jobs,
                        lock,
                        after_event_id=int(cursor or 0),
                        latest_event=latest,
                    )
                    _print_event_record(payload, jsonl=args.jsonl)
                    last_heartbeat = lock.heartbeat_at

            terminal = stream_terminal(jobs, lock) if scoped else None
            if (
                args.follow
                and terminal is not None
                and terminal_seen
                and (not events or len(events) < args.limit)
            ):
                payload = {
                    "type": "stream_end",
                    "after_event_id": int(cursor or 0),
                    "job_ids": [job.id for job in jobs],
                    **terminal,
                }
                _print_event_record(payload, jsonl=args.jsonl)
                return int(terminal["exit_code"])
            # The runner commits a job's final status before the event that
            # announces it, so the stream reads the events once more after it
            # first sees the final status, and only then ends.
            terminal_seen = terminal is not None
            if not args.follow:
                return 0
            if len(events) >= args.limit:
                continue
            time.sleep(args.poll_interval)
    except KeyboardInterrupt:
        payload = {
            "type": "stream_end",
            "reason": "interrupted",
            "exit_code": 130,
            "after_event_id": int(cursor or 0),
        }
        _print_event_record(payload, jsonl=args.jsonl)
        return 130
    finally:
        if conn is not None:
            conn.close()


def cmd_inspect(args: argparse.Namespace) -> int:
    if not 1 <= args.event_limit <= 200:
        raise QueueError("--event-limit must be between 1 and 200")
    config = config_from_args(args)
    payload = inspect_job_payload(
        config,
        args.job_id,
        event_limit=args.event_limit,
    )
    if args.json:
        dump_json(payload)
    else:
        progress = payload["progress"]
        gate = progress.get("gate")
        gate_text = f" · gate {gate['index']}/{gate['total']} {gate['name']}" if gate else ""
        print(_job_result_line(payload["job"]))
        print(
            f"phase: {progress['phase']} · {progress['state']}{gate_text} · "
            f"elapsed {progress['elapsed_seconds']}s"
        )
        print(f"heartbeat: {progress['heartbeat_at'] or 'none'} ({progress['lease_liveness']})")
        outcome = payload["outcome"]
        print(f"outcome: {outcome['severity']} / {outcome['category']}")
        if outcome["severity"] in {"failure", "warning"} and outcome["message"]:
            print(f"reason: {outcome['message']}")
        if payload.get("retry_command"):
            print(
                "After fixing the cause, commit any branch changes and retry from "
                f"its clean owning worktree: {payload['retry_command']}"
            )
    return 0


def _normalized_since(value: str) -> str:
    try:
        return normalize_since(value)
    except ValueError as exc:
        raise QueueError(str(exc)) from exc


def cmd_history(args: argparse.Namespace) -> int:
    if not 1 <= args.limit <= 1000:
        raise QueueError("--limit must be between 1 and 1000")
    config = config_from_args(args)
    payload = history_payload(
        config,
        since=_normalized_since(args.since),
        limit=args.limit,
    )
    if args.json:
        dump_json(payload)
    else:
        if not payload["items"]:
            print("no history in the selected window")
        for item in payload["items"]:
            duration = item["duration_seconds"]
            duration_text = f"{duration:.3f}s" if duration is not None else "n/a"
            label = item["train_id"] or item["key"]
            print(f"{label} {item['status']} jobs={len(item['jobs'])} duration={duration_text}")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    config = config_from_args(args)
    payload = stats_payload(config, since=_normalized_since(args.since))
    if args.json:
        dump_json(payload)
    else:
        trains = payload["trains"]
        rate = trains["land_rate"]
        rate_text = f"{rate * 100:.1f}%" if rate is not None else "n/a"
        print(
            f"trains: {trains['total']} total · {trains['landed']} landed · "
            f"{trains['blocked']} blocked · {trains['failed']} failed · "
            f"{trains['canceled']} canceled · {trains['open']} open"
        )
        print(f"land rate: {rate_text}")
        terminal_rate = trains["terminal_land_rate"]
        terminal_rate_text = f"{terminal_rate * 100:.1f}%" if terminal_rate is not None else "n/a"
        print(f"terminal land rate: {terminal_rate_text} (includes canceled outcomes)")
        reasons = {
            reason: count
            for reason, count in payload["outcomes"]["not_landed_reason_counts"].items()
            if count
        }
        if reasons:
            print(
                "not landed: "
                + " · ".join(
                    f"{reason.replace('_', ' ')}={count}" for reason, count in reasons.items()
                )
            )
        print(
            f"duration: median={payload['median_duration_seconds']}s "
            f"p95={payload['p95_duration_seconds']}s · "
            f"average queue={payload['average_queue_seconds']}s"
        )
        validation_runs = payload["validation"]["runs"]
        validation_failure_rate = validation_runs["failure_rate"]
        validation_failure_text = (
            f"{validation_failure_rate * 100:.1f}%"
            if validation_failure_rate is not None
            else "n/a"
        )
        print(
            f"validation runs: attempted={validation_runs['attempted']} · "
            f"with failure={validation_runs['runs_with_failure']}/"
            f"{validation_runs['failure_rate_denominator']} "
            f"({validation_failure_text})"
        )
        validated_trains = payload["validation"]["trains"]
        deployment_rate = validated_trains["deployment_rate"]
        deployment_rate_text = (
            f"{deployment_rate * 100:.1f}%" if deployment_rate is not None else "n/a"
        )
        print(
            f"validated trains: deployed={validated_trains['deployed']}/"
            f"{validated_trains['total']} ({deployment_rate_text}) · "
            f"pending={validated_trains['pending']} · "
            f"superseded={validated_trains['superseded']}"
        )
        batching = payload["batching"]
        jobs_per_run = batching["jobs_per_run"]
        multi_rate = batching["multi_job_run_rate"]
        multi_rate_text = f"{multi_rate * 100:.1f}%" if multi_rate is not None else "n/a"
        print(
            f"batching: observed={batching['observed_runs']} · "
            f"jobs/run median={jobs_per_run['median']} "
            f"p95={jobs_per_run['p95']} · "
            f"multi-job={batching['multi_job_runs']}/"
            f"{batching['runs_with_job_count']} ({multi_rate_text})"
        )
        savings = batching["estimated_savings"]
        print(
            "batch savings estimate: "
            f"gate executions={savings['estimated_gate_executions_avoided']} · "
            f"gate seconds={savings['estimated_gate_seconds_avoided']}"
        )
        recovery = payload["recovery"]
        operation_counts = recovery["operation_counts"]
        print(
            "recovery operations: "
            f"observed={recovery['observed_invocations']} · "
            f"reconcile={operation_counts['reconcile']} · "
            f"recover={operation_counts['recover']} · "
            f"incomplete={recovery['state_counts']['incomplete']} · "
            f"tracking since={recovery['tracking_started_at']}"
        )
        for gate in payload["gates"]:
            rate = gate["reuse_rate"]
            reuse = f"{rate:.1%}" if rate is not None else "n/a"
            print(
                f"gate {gate['name']}: runs={gate['runs']} reuse={reuse} "
                f"median={gate['median_seconds']}s p95={gate['p95_seconds']}s"
            )
        latency = payload["latency"]
        for label, timing in (
            ("queue wait", latency["queue_wait"]),
            ("approval wait", latency["approval_wait"]),
            ("validation run", latency["runs"]["validate"]),
            ("deploy run", latency["runs"]["deploy"]),
        ):
            print(
                f"{label}: samples={timing['samples']} "
                f"median={timing['median_seconds']}s "
                f"p95={timing['p95_seconds']}s"
            )
        for phase in latency["phases"]:
            print(
                f"phase {phase['mode']}/{phase['name']}: "
                f"samples={phase['samples']} "
                f"median={phase['median_seconds']}s "
                f"p95={phase['p95_seconds']}s"
            )
        current = payload["current"]
        window = current["window"]
        print(
            "current window: "
            f"{window['complete_runs']}/{window['limit']} latest complete runs · "
            f"{window['started_at'] or 'n/a'} → {window['ended_at'] or 'n/a'}"
        )
        for gate in current["gates"]:
            print(
                f"current gate {gate['name']}: runs={gate['runs']} "
                f"median={gate['median_seconds']}s p95={gate['p95_seconds']}s"
            )
        for recommendation in payload["recommendations"]:
            print(f"recommendation {recommendation['code']}: {recommendation['summary']}")
        for gap in payload["evidence_gaps"]:
            print(f"evidence gap {gap['metric']}: {gap['reason']}")
    return 0


def _read_job_and_lock(conn, job_id: int):
    return get_job(conn, job_id), get_lock(conn)


def _safe_log_path(config: MergetrainConfig, job: Job) -> Path | None:
    if not job.log_path:
        return None
    root = config.state.logs.expanduser().resolve()
    candidate = Path(job.log_path).expanduser().resolve()
    if candidate != root and root not in candidate.parents:
        raise QueueError(f"refusing log path outside configured state.logs directory: {candidate}")
    return candidate


def cmd_logs(args: argparse.Namespace) -> int:
    if args.tail < 0:
        raise QueueError("--tail must be zero or greater")
    if not 0.05 <= args.poll_interval <= 60:
        raise QueueError("--poll-interval must be between 0.05 and 60 seconds")
    config = config_from_args(args)
    conn = connect(config.state.db, read_only=True)
    try:
        while True:
            job, lock = _read_job_and_lock(conn, args.job_id)
            log_path = _safe_log_path(config, job)
            if log_path is not None and log_path.exists():
                break
            terminal = stream_terminal([job], lock)
            if not args.follow or terminal is not None:
                raise QueueError(f"log is not available for job {job.id}")
            time.sleep(args.poll_interval)

        with log_path.open("r", encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()
            if args.tail:
                sys.stdout.writelines(lines[-args.tail :])
                sys.stdout.flush()
            if not args.follow:
                return 0
            while True:
                chunk = handle.read()
                if chunk:
                    sys.stdout.write(chunk)
                    sys.stdout.flush()
                job, lock = _read_job_and_lock(conn, args.job_id)
                terminal = stream_terminal([job], lock)
                if terminal is not None:
                    quiet_polls = 0
                    while quiet_polls < 2:
                        time.sleep(args.poll_interval)
                        trailing = handle.read()
                        if trailing:
                            sys.stdout.write(trailing)
                            sys.stdout.flush()
                            quiet_polls = 0
                        else:
                            quiet_polls += 1
                    return int(terminal["exit_code"])
                time.sleep(args.poll_interval)
    except KeyboardInterrupt:
        print("mergetrain: log follow interrupted", file=sys.stderr)
        return 130
    finally:
        conn.close()


def _config_drift(config: MergetrainConfig, *, repo_root: str) -> dict[str, Any]:
    local_path = config.config_path.resolve()
    local_exists = config.config_exists and local_path.is_file()
    payload: dict[str, Any] = {
        "state": "unavailable",
        "comparable": False,
        "matches": None,
        "local": {
            "exists": local_exists,
            "path": str(local_path),
            "blob_sha": "",
        },
        "integration": {
            "ref": config.git.integration_ref,
            "ref_exists": False,
            "config_exists": False,
            "blob_sha": "",
        },
    }
    if not repo_root:
        payload["state"] = "git_unavailable"
        return payload
    repo_path = Path(_config_checkout_root(config, repo_root=repo_root)).resolve()
    try:
        relative_path = local_path.relative_to(repo_path).as_posix()
    except ValueError:
        payload["state"] = "config_outside_repo"
        return payload
    payload["local"]["path"] = relative_path
    if not local_exists:
        payload["state"] = "local_config_missing"
        return payload

    integration_ref = config.git.integration_tracking_ref
    ref_exists = git_ref_exists(config.repo, integration_ref)
    payload["integration"]["ref_exists"] = ref_exists
    if not ref_exists:
        payload["state"] = "integration_ref_missing"
        return payload

    local_sha = git_output_or_empty(["hash-object", "--", relative_path], cwd=repo_path)
    integration_sha = git_output_or_empty(
        ["rev-parse", "--verify", f"{integration_ref}:{relative_path}"],
        cwd=repo_path,
    )
    payload["local"]["blob_sha"] = local_sha
    payload["integration"]["blob_sha"] = integration_sha
    payload["integration"]["config_exists"] = bool(integration_sha)
    if not local_sha:
        payload["state"] = "local_config_unreadable"
        return payload
    if not integration_sha:
        payload["state"] = "integration_config_missing"
        return payload

    matches = local_sha == integration_sha
    payload["state"] = "in_sync" if matches else "drifted"
    payload["comparable"] = True
    payload["matches"] = matches
    return payload


def _config_checkout_root(config: MergetrainConfig, *, repo_root: str) -> str:
    """The checkout of this repository that holds the configuration file.

    Started in a linked task worktree, mergetrain runs the control checkout's
    ``.mergetrain.yaml``, so drift is judged there. Judged against the task
    worktree, that file looked outside the repository and drift went unreported.
    A file in another repository stays outside.
    """

    config_dir = config.config_path.resolve().parent
    if not config_dir.is_dir():
        return repo_root
    config_root = git_repo_root(config_dir)
    if not config_root or git_common_dir(config_dir) != git_common_dir(config.repo):
        return repo_root
    return config_root


def _doctor_recommendations(
    config: MergetrainConfig,
    config_drift: dict[str, Any],
    validated_trains: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    recommendations: list[dict[str, Any]] = []
    if config_drift["state"] == "drifted":
        recommendations.append(
            {
                "code": "operator_config_drift",
                "severity": "warning",
                "summary": (
                    "The operator checkout configuration differs from the "
                    "known integration-ref configuration."
                ),
                "evidence": {
                    "local_blob_sha": config_drift["local"]["blob_sha"],
                    "integration_ref": config_drift["integration"]["ref"],
                    "integration_blob_sha": config_drift["integration"]["blob_sha"],
                },
                "actions": [
                    "review the configuration diff before queue-advancing commands",
                    "synchronize a clean operator checkout without discarding local work",
                ],
            }
        )
    redundant = [
        gate
        for gate in config.gates
        if is_redundant_builtin_diff_check(
            gate,
            integration_ref=config.git.integration_ref,
        )
    ]
    if redundant:
        recommendations.append(
            {
                "code": "redundant_builtin_diff_check",
                "severity": "info",
                "summary": (
                    "The configured diff-check exactly repeats mergetrain's "
                    "built-in integrity gate and is ignored at runtime."
                ),
                "evidence": {
                    "configured_gate_count": len(redundant),
                    "gate": "diff-check",
                    "run": redact_secrets(redundant[0].run),
                },
                "actions": [
                    "remove the redundant diff-check entry from .mergetrain.yaml",
                ],
            }
        )
    changed_trains = [
        train
        for train in validated_trains
        if train.get("integration_changed_since_validation") is True
    ]
    if changed_trains:
        recommendations.append(
            {
                "code": "validated_train_base_changed",
                "severity": "warning",
                "summary": (
                    "A validated train's base differs from the locally observed "
                    "integration ref; its earlier gate result is not current deploy "
                    "evidence."
                ),
                "evidence": {
                    "integration_ref": config.git.integration_ref,
                    "current_integration_sha": changed_trains[0]["current_integration_sha"],
                    "trains": [
                        {
                            "train_id": train["train_id"],
                            "validation_base_sha": train["validation_base_sha"],
                            "job_ids": train["job_ids"],
                            "branches": train["branches"],
                        }
                        for train in changed_trains
                    ],
                },
                "actions": [
                    "summarize task intent, changes, destination refs, gates, and reassembly risk in human terms",
                    "expect deploy to reassemble the train and evaluate the configured gate policy before any push",
                    "do not ask the user to repeat an opaque train ID",
                ],
            }
        )
    return recommendations
