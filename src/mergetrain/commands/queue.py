"""Queue mutation commands."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from ..cli_support import (
    _preflight_config,
    _recovery_next_action,
    config_from_args,
    dump_json,
)
from ..command_runner import run_command
from ..config import MergetrainConfig
from ..deploy_plan import deploy_destination_sha, deploy_execution_policy_sha
from ..errors import CommandFailed, MergetrainError, QueueError
from ..git_ops import (
    git_common_dir,
    git_current_branch,
    git_dirty_paths,
    git_repo_root,
    git_rev_parse,
    git_worktree_clean,
    git_worktrees_for_branch,
)
from ..path_gates import any_path_matches, parse_name_status_z
from ..persistence.connection import connect
from ..persistence.jobs import (
    SupersedeReplacement,
    cancel_job,
    counts,
    dismiss_job,
    enqueue_job,
    get_job,
    is_reconcile_conflict,
    job_exists,
    list_dismissable_jobs,
    nonterminal_branch_jobs,
    refuse_reconcile_conflict,
    retry_job,
    supersede_validated_train,
    validated_train_summaries,
)
from ..snapshot import next_action as _doctor_next_action


def _capture_sha_or_error(path: Path, ref: str, *, label: str) -> str:
    try:
        return git_rev_parse(path, ref)
    except CommandFailed as exc:
        raise QueueError(f"could not capture {label} SHA for {ref}: {exc}") from exc


def _validate_enqueue_worktree(
    worktree: Path,
    branch: str,
    *,
    repo: Path,
) -> None:
    if not worktree.exists():
        raise QueueError(f"worktree does not exist: {worktree}")
    if not git_repo_root(worktree):
        raise QueueError(f"not a git worktree: {worktree}")
    if not git_worktree_clean(worktree):
        dirty = git_dirty_paths(worktree)
        hint = f" ({', '.join(dirty)})" if dirty else ""
        raise QueueError(
            f"worktree has uncommitted changes{hint}; commit or stash them. "
            "(mergetrain's own .mergetrain/ state is "
            "self-ignored — if it appears here, upgrade mergetrain.)"
        )
    current = git_current_branch(worktree)
    if current != branch:
        raise QueueError(f"current branch {current!r} does not match --branch {branch!r}")
    repo_common = git_common_dir(repo)
    worktree_common = git_common_dir(worktree)
    if repo_common is None or worktree_common != repo_common:
        raise QueueError(
            f"worktree does not belong to the configured repository: {worktree}"
        )


def _resolve_enqueue_worktree(
    *,
    repo: Path,
    branch: str,
    explicit_worktree: str | None,
) -> Path:
    """Resolve one branch-owning worktree without expanding the public input."""

    if not repo.exists():
        raise QueueError(f"repository does not exist: {repo}")
    if explicit_worktree:
        return Path(explicit_worktree).expanduser().resolve()
    if git_current_branch(repo) == branch:
        return repo.resolve()

    candidates = git_worktrees_for_branch(repo, branch)
    if len(candidates) == 1:
        return candidates[0].expanduser().resolve()
    if not candidates:
        raise QueueError(
            f"branch {branch!r} is not checked out in a live worktree for "
            f"repository {repo}"
        )
    rendered = ", ".join(str(path) for path in candidates)
    raise QueueError(
        f"branch {branch!r} is checked out in multiple live worktrees: {rendered}"
    )


def _capture_job_head(
    config: MergetrainConfig, worktree: Path, branch: str, base_sha: str
) -> str:
    head = _capture_sha_or_error(worktree, f"refs/heads/{branch}", label="head")
    rules = [r for r in config.path_policies if any_path_matches(r.branches, (branch,))]
    if not rules:
        return head

    # The command runner retains only a text tail. Preserve every filename byte
    # (including embedded CR/LF) and treat a rename as a deletion and addition.
    try:
        with TemporaryDirectory() as directory:
            output = Path(directory) / "paths"
            run_command(
                [
                    "git", "diff", "--merge-base", "--name-status", "-z", "--no-renames",
                    "--no-relative", "--ignore-submodules=none", f"--output={output}",
                    base_sha, head, "--",
                ],
                cwd=config.repo,
                timeout_seconds=config.queue.command_timeout_seconds,
            )
            paths = parse_name_status_z(output.read_bytes().decode("utf-8"))
    except (MergetrainError, OSError, ValueError) as exc:
        raise QueueError(f"cannot determine changed paths for {branch}: {exc}") from exc

    violations = [
        repr(path) for path in paths
        if any(
            any_path_matches(rule.deny, (path,))
            or (rule.allow and not any_path_matches(rule.allow, (path,)))
            for rule in rules
        )
    ]
    if violations:
        raise QueueError(f"path policy violation for {branch}: {', '.join(violations)}")
    return head


def cmd_enqueue(args: argparse.Namespace) -> int:
    config = config_from_args(args)
    _preflight_config(config)
    # Keep the public MCP path at task + branch. If the configured checkout is
    # not on that branch, Git's own worktree registry supplies the unique live
    # owner. An explicit CLI --worktree remains authoritative.
    worktree = _resolve_enqueue_worktree(
        repo=config.repo,
        branch=args.branch,
        explicit_worktree=args.worktree,
    )
    _validate_enqueue_worktree(worktree, args.branch, repo=config.repo)
    # v3 has one enqueue path: verify a clean owning worktree and derive both
    # identities from Git. User-supplied SHAs and readiness bypasses no longer
    # exist, so the queue row always describes the branch that was inspected.
    base_sha = _capture_sha_or_error(config.repo, config.git.integration_tracking_ref, label="base")
    head_sha = _capture_job_head(config, worktree, args.branch, base_sha)
    approval_destination_sha = deploy_destination_sha(config) if args.auto else ""
    approval_execution_policy_sha = deploy_execution_policy_sha(config) if args.auto else ""
    conn = connect(config.state.db)
    try:
        job = enqueue_job(
            conn,
            task=args.task,
            branch=args.branch,
            worktree_path=str(worktree),
            base_sha=base_sha,
            head_sha=head_sha,
            note=args.note or "",
            allow_duplicate=False,
            auto_deploy=args.auto,
            approval_destination_sha=approval_destination_sha,
            approval_execution_policy_sha=approval_execution_policy_sha,
        )
    finally:
        conn.close()
    payload = {"ok": True, "job": job.to_dict()}
    if args.json:
        dump_json(payload)
    else:
        print(f"queued job {job.id}: {job.task} ({job.branch})")
    return 0


def cmd_retry(args: argparse.Namespace) -> int:
    """Replace a blocked/failed row with a freshly SHA-pinned queue job."""

    config = config_from_args(args)
    _preflight_config(config)
    conn = connect(config.state.db)
    try:
        original = get_job(conn, args.job_id)
        if original.status not in {"blocked", "failed"}:
            raise QueueError(
                f"only a blocked or failed job can be retried (job {original.id} "
                f"is {original.status})"
            )
        # Refuse before the fetch and rebase below touch the worktree.
        refuse_reconcile_conflict(original, "retry", force=args.force)
        repair_branch = args.branch or original.branch
        if args.branch:
            worktree = _resolve_enqueue_worktree(
                repo=config.repo, branch=repair_branch, explicit_worktree=None,
            )
        elif not original.worktree_path:
            raise QueueError(
                f"job {original.id} has no recorded worktree path; enqueue its "
                "fixed branch manually"
            )
        else:
            worktree = Path(original.worktree_path).expanduser().resolve()
        _validate_enqueue_worktree(worktree, repair_branch, repo=config.repo)
        if args.rebase:
            # Fetch/rebase before any queue mutation. A conflict intentionally
            # leaves the worktree in rebase state for the user to resolve, while
            # the original blocked/failed row remains untouched.
            run_command(["git", "fetch", config.git.remote], cwd=worktree)
            run_command(["git", "rebase", config.git.integration_tracking_ref], cwd=worktree)
            _validate_enqueue_worktree(worktree, repair_branch, repo=config.repo)

        base_sha = _capture_sha_or_error(config.repo, config.git.integration_tracking_ref, label="base")
        head_sha = _capture_job_head(config, worktree, repair_branch, base_sha)
        current_destination_sha = ""
        current_execution_policy_sha = ""
        if original.auto_deploy or args.auto:
            current_execution_policy_sha = deploy_execution_policy_sha(config)
            try:
                current_destination_sha = deploy_destination_sha(config)
            except MergetrainError:
                # Retry remains available for repair, but cannot inherit an
                # unattended approval when the endpoint is no longer provable.
                current_destination_sha = ""
        dismissed, replacement = retry_job(
            conn,
            original.id,
            base_sha=base_sha,
            head_sha=head_sha,
            current_approval_destination_sha=current_destination_sha,
            current_approval_execution_policy_sha=current_execution_policy_sha,
            preserve_order=config.queue.processing == "ordered",
            branch=repair_branch,
            worktree_path=str(worktree),
            renew_auto=args.auto,
            force=args.force,
        )
        next_action = _recovery_next_action(conn, config)
    finally:
        conn.close()
    payload = {
        "ok": True,
        "dismissed_job": dismissed.to_dict(),
        "job": replacement.to_dict(),
        "next_action": next_action,
    }
    if args.json:
        dump_json(payload)
    else:
        print(
            f"retried job {dismissed.id} as {replacement.id}: "
            f"{replacement.task} ({replacement.branch})"
        )
        print(f"next action: {next_action}")
    return 0


def cmd_supersede(args: argparse.Namespace) -> int:
    """Replace one validated train without transferring its approval."""

    config = config_from_args(args)
    _preflight_config(config)
    base_sha = _capture_sha_or_error(config.repo, config.git.integration_tracking_ref, label="base")
    replacements: list[SupersedeReplacement] = []
    for task, branch, worktree_value in args.replacement:
        worktree = Path(worktree_value).expanduser().resolve()
        _validate_enqueue_worktree(worktree, branch, repo=config.repo)
        head_sha = _capture_job_head(config, worktree, branch, base_sha)
        replacements.append(
            SupersedeReplacement(
                task=task,
                branch=branch,
                worktree_path=str(worktree),
                base_sha=base_sha,
                head_sha=head_sha,
                note=args.note or "",
            )
        )

    conn = connect(config.state.db)
    try:
        result = supersede_validated_train(
            conn,
            args.train_id,
            replacements,
        )
        validated_trains = validated_train_summaries(conn)
        next_action = _doctor_next_action(
            {
                "lock": None,
                "counts": counts(conn),
                "validated_trains": validated_trains,
                "gc": {"worktree_candidates": []},
                "config_exists": config.config_exists,
            },
            config_version=config.config_version,
        )
    finally:
        conn.close()
    payload = {
        "ok": True,
        "supersession_id": result["supersession_id"],
        "superseded_train_id": result["superseded_train_id"],
        "superseded_jobs": [job.to_dict() for job in result["superseded_jobs"]],
        "replacement_jobs": [job.to_dict() for job in result["replacement_jobs"]],
        "next_action": next_action,
    }
    if args.json:
        dump_json(payload)
    else:
        replacement_ids = ", ".join(str(job["id"]) for job in payload["replacement_jobs"])
        print(f"superseded train {payload['superseded_train_id']} with job(s) {replacement_ids}")
        print(f"next action: {next_action}")
    return 0


def _resolve_target(conn: sqlite3.Connection, args: argparse.Namespace, *, action: str) -> int:
    job_id = args.job if args.job is not None else args.job_id
    if job_id is not None:
        if not job_exists(conn, job_id):
            raise QueueError(
                f"job not found: {job_id}; check 'mergetrain status' for the job id"
            )
        return job_id
    token = args.branch
    jobs = nonterminal_branch_jobs(conn, token)
    if not jobs:
        states = (
            "blocked or failed"
            if action == "dismiss"
            else "queued, in_progress, validated, blocked, or failed"
        )
        raise QueueError(
            f"no active job on branch '{token}' ({action} takes a job id in: "
            f"{states}); check 'mergetrain status' for job ids"
        )
    if len(jobs) > 1:
        matches = ", ".join(f"{job.id} ({job.status})" for job in jobs)
        raise QueueError(
            f"branch '{token}' has multiple active jobs: {matches}; pass a job id"
        )
    return jobs[0].id


def cmd_dismiss(args: argparse.Namespace) -> int:
    """Clear superseded blocked/failed jobs so they stop pinning next_action.

    Non-destructive by construction: it only touches jobs that already failed
    to land, never queued or in-progress work.
    """

    config = config_from_args(args)
    conn = connect(config.state.db)
    try:
        if args.all:
            targets = list_dismissable_jobs(conn)
        else:
            targets = [get_job(conn, _resolve_target(conn, args, action="dismiss"))]
        dismissed: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        for target in targets:
            if args.all and not args.force and is_reconcile_conflict(target):
                # A push that may have landed is never swept up by --all (#224).
                skipped.append(
                    {"id": target.id, "branch": target.branch, "reason": "reconcile_conflict"}
                )
                continue
            dismissed.append(
                dismiss_job(conn, target.id, note=args.note or "", force=args.force).to_dict()
            )
        next_action = _recovery_next_action(conn, config)
    finally:
        conn.close()
    payload = {"ok": True, "dismissed": dismissed, "skipped": skipped, "next_action": next_action}
    if args.json:
        dump_json(payload)
    else:
        if not dismissed and not skipped:
            print("no blocked/failed jobs to dismiss")
        for job in dismissed:
            print(f"dismissed job {job['id']}: {job['branch']}")
        for item in skipped:
            print(
                f"kept job {item['id']}: {item['branch']} is a reconcile conflict whose "
                "push may have landed; run 'mergetrain reconcile'"
            )
        print(f"next action: {next_action}")
    return 0


def cmd_cancel(args: argparse.Namespace) -> int:
    config = config_from_args(args)
    conn = connect(config.state.db)
    try:
        job_id = _resolve_target(conn, args, action="cancel")
        job = cancel_job(conn, job_id, note=args.note or "")
    finally:
        conn.close()
    if args.json:
        dump_json({"ok": True, "job": job.to_dict()})
    else:
        action = "cancellation requested for" if job.cancel_requested_at else "canceled"
        print(f"{action} job {job.id}: {job.branch}")
    return 0
