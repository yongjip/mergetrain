"""Argument parsing and dispatch for the mergetrain CLI."""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from collections.abc import Sequence
from contextlib import suppress
from pathlib import Path
from typing import NoReturn

from . import __version__
from .cli_support import (
    GLOBAL_OPTIONS_WITH_VALUES,
    _dump_jsonl,
    _error_payload,
    dump_json,
    normalize_global_options,
)
from .commands.daemon import cmd_daemon
from .commands.deploy import (
    cmd_deploy,
    cmd_validate,
)
from .commands.hub import (
    cmd_hub_add,
    cmd_hub_daemon,
    cmd_hub_remove,
    cmd_hub_status,
)
from .commands.inspection import (
    cmd_events,
    cmd_history,
    cmd_inspect,
    cmd_logs,
    cmd_stats,
    cmd_status,
)
from .commands.queue import (
    cmd_cancel,
    cmd_dismiss,
    cmd_enqueue,
    cmd_retry,
    cmd_supersede,
)
from .commands.recovery import cmd_gc, cmd_reconcile, cmd_unlock, cmd_verify
from .commands.setup import cmd_demo, cmd_init, cmd_mcp
from .contract import CONTRACT_VERSION
from .errors import (
    CommandFailed,
    ConfigError,
    DuplicateActiveBranch,
    MergetrainError,
    QueueBusy,
    QueueError,
    redact_secrets,
)
from .persistence.transactions import is_busy

PUBLIC_COMMANDS = ("init", "status", "enqueue", "validate", "deploy", "inspect")


def _public_command_error(message: str) -> str:
    if message.startswith(
        (
            "argument command: invalid choice:",
            f"argument {{{','.join(PUBLIC_COMMANDS)}}}: invalid choice:",
        )
    ):
        match = re.search(r"invalid choice: ([^ ]+)", message)
        invalid = match.group(1) if match else "unknown"
        choices = ", ".join(repr(command) for command in PUBLIC_COMMANDS)
        return f"argument command: invalid choice: {invalid} (choose from {choices})"
    return message


class _PublicArgumentParser(argparse.ArgumentParser):
    """Keep command discovery bounded and machine parse failures catchable."""

    def error(self, message: str) -> NoReturn:
        message = _public_command_error(message)
        super().error(message)


class _StructuredArgumentParser(_PublicArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise argparse.ArgumentError(None, _public_command_error(message))


class _SingleTarget(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise argparse.ArgumentError(self, "select exactly one target")
        setattr(namespace, self.dest, True if self.nargs == 0 else values)


def _add_target(parser: argparse.ArgumentParser, *, allow_all: bool = False) -> None:
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("job_id", nargs="?", type=int, metavar="JOB_ID")
    target.add_argument("--job", type=int, action=_SingleTarget, metavar="JOB_ID")
    target.add_argument("--branch", action=_SingleTarget, help="Branch with one active job")
    if allow_all:
        target.add_argument("--all", nargs=0, action=_SingleTarget, help="Dismiss every blocked/failed job")


def build_parser(*, structured_errors: bool = False) -> argparse.ArgumentParser:
    parser_class = _StructuredArgumentParser if structured_errors else _PublicArgumentParser
    parser = parser_class(prog="mergetrain")
    parser.add_argument("--version", action="version", version=f"mergetrain {__version__}")
    parser.add_argument("--config", help="Path to .mergetrain.yaml")
    parser.add_argument("--repo", default=str(Path.cwd()), help="Repository root or worktree path")
    parser.add_argument("--db", help="Override SQLite DB path")
    subparsers = parser.add_subparsers(
        dest="command",
        metavar="{init,status,enqueue,validate,deploy,inspect}",
        title="core commands",
        parser_class=parser_class,
    )

    # Register the durable product grammar first and in lifecycle order. Hidden
    # operator commands are configured below but never disturb default help.
    p_init = subparsers.add_parser("init", help="Print or write starter config and agent docs")
    p_status = subparsers.add_parser("status", help="Show queue state and the next action")
    p_enqueue = subparsers.add_parser(
        "enqueue", help="Add a task branch to the integration queue"
    )
    p_validate = subparsers.add_parser(
        "validate", help="Assemble and test queued work without pushing"
    )
    p_deploy = subparsers.add_parser(
        "deploy", help="Validate if needed, approve one exact plan, and push"
    )
    p_inspect = subparsers.add_parser(
        "inspect", help="Inspect one job, its latest run, and train outcome"
    )

    p_init.add_argument("--project", help="Project name for config and worktree prefixes")
    init_mode = p_init.add_mutually_exclusive_group()
    init_mode.add_argument(
        "--write", action="store_true", help="Write .mergetrain.yaml and agent docs"
    )
    init_mode.add_argument(
        "--refresh-instructions",
        action="store_true",
        help="Refresh generated agent docs without touching config",
    )
    p_init.set_defaults(func=cmd_init)

    p_demo = subparsers.add_parser("demo")
    p_demo.add_argument(
        "--dir",
        dest="directory",
        help="Empty or absent sandbox directory (default: a temporary directory)",
    )
    p_demo.add_argument("--keep", action="store_true", help="Keep the sandbox after success")
    p_demo.add_argument("--pause", action="store_true", help="Wait for Enter between steps")
    p_demo.add_argument(
        "--brief",
        action="store_true",
        help="Show only milestone results (useful for recordings and presentations)",
    )
    p_demo.set_defaults(func=cmd_demo)

    p_mcp = subparsers.add_parser("mcp")
    p_mcp.set_defaults(func=cmd_mcp)

    p_enqueue.add_argument("--task", required=True)
    p_enqueue.add_argument("--branch", required=True)
    p_enqueue.add_argument("--worktree")
    p_enqueue.add_argument("--note", default="")
    p_enqueue.add_argument("--auto", action="store_true", help=argparse.SUPPRESS)
    p_enqueue.add_argument("--json", action="store_true")
    p_enqueue.set_defaults(func=cmd_enqueue)

    p_retry = subparsers.add_parser("retry")
    p_retry.add_argument("job_id", type=int)
    p_retry.add_argument(
        "--branch", help="Use a clean repair branch while preserving the original task checkout",
    )
    p_retry.add_argument("--auto", action="store_true", help=argparse.SUPPRESS)
    p_retry.add_argument(
        "--rebase",
        action="store_true",
        help="Fetch and rebase the owning branch before replacing the queue job",
    )
    p_retry.add_argument(
        "--force",
        action="store_true",
        help="Recovery authority: also retry a reconcile conflict whose push may have landed",
    )
    p_retry.add_argument("--json", action="store_true")
    p_retry.set_defaults(func=cmd_retry)

    p_supersede = subparsers.add_parser("supersede")
    p_supersede.add_argument("--train-id", required=True)
    p_supersede.add_argument(
        "--replacement",
        action="append",
        nargs=3,
        required=True,
        metavar=("TASK", "BRANCH", "WORKTREE"),
        help=("Replacement task, branch, and clean owning worktree; repeat for a replacement set"),
    )
    p_supersede.add_argument("--note", default="")
    p_supersede.add_argument("--json", action="store_true")
    p_supersede.set_defaults(func=cmd_supersede)

    p_status.add_argument("--json", action="store_true")
    p_status.add_argument("--limit", type=int, default=10)
    p_status.add_argument(
        "--diagnose",
        action="store_true",
        help="Include configuration, Git, runtime, and lock diagnostics",
    )
    p_status.set_defaults(func=cmd_status)

    p_events = subparsers.add_parser("events")
    event_scope = p_events.add_mutually_exclusive_group()
    event_scope.add_argument("--job", dest="job_id", type=int, help="Scope to one job run history")
    event_scope.add_argument("--train-id", help="Scope to one validated train")
    p_events.add_argument("--after", type=int, help="Resume after this event ID (exclusive)")
    p_events.add_argument("--limit", type=int, default=200)
    p_events.add_argument("--follow", action="store_true")
    p_events.add_argument(
        "--jsonl",
        action="store_true",
        help="Emit one compact JSON object per line",
    )
    p_events.add_argument("--poll-interval", type=float, default=0.5)
    p_events.set_defaults(func=cmd_events)

    p_inspect.add_argument("job_id", type=int)
    p_inspect.add_argument("--event-limit", type=int, default=100)
    p_inspect.add_argument("--json", action="store_true")
    p_inspect.set_defaults(func=cmd_inspect)

    p_history = subparsers.add_parser("history")
    p_history.add_argument("--since", default="", help="ISO-8601 lower time bound")
    p_history.add_argument("--limit", type=int, default=50)
    p_history.add_argument("--json", action="store_true")
    p_history.set_defaults(func=cmd_history)

    p_stats = subparsers.add_parser("stats")
    p_stats.add_argument("--since", default="", help="ISO-8601 lower time bound")
    p_stats.add_argument("--json", action="store_true")
    p_stats.set_defaults(func=cmd_stats)

    p_logs = subparsers.add_parser("logs")
    p_logs.add_argument("job_id", type=int)
    p_logs.add_argument("--follow", action="store_true")
    p_logs.add_argument("--tail", type=int, default=200)
    p_logs.add_argument("--poll-interval", type=float, default=0.5)
    p_logs.set_defaults(func=cmd_logs)

    p_validate.add_argument("--keep-worktree", action="store_true", help=argparse.SUPPRESS)
    p_validate.add_argument("--json", action="store_true")
    p_validate.set_defaults(func=cmd_validate)

    p_deploy.add_argument("--keep-worktree", action="store_true", help=argparse.SUPPRESS)
    p_deploy.add_argument("--json", action="store_true")
    p_deploy.add_argument("--expected-plan", default="", help=argparse.SUPPRESS)
    p_deploy.add_argument("--train-id", default="", help=argparse.SUPPRESS)
    p_deploy.set_defaults(func=cmd_deploy)

    p_daemon = subparsers.add_parser("daemon")
    p_daemon.add_argument("--interval", type=int)
    p_daemon.add_argument("--once", action="store_true")
    p_daemon.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate manual queued jobs and pause when one validated train exists",
    )
    p_daemon.add_argument(
        "--notify",
        action="store_true",
        help="Notify configured transitions via the optional webhook",
    )
    p_daemon.add_argument("--keep-worktree", action="store_true")
    p_daemon.set_defaults(func=cmd_daemon)

    p_gc = subparsers.add_parser("gc")
    p_gc.add_argument("--json", action="store_true")
    p_gc.add_argument("--apply", action="store_true")
    p_gc.add_argument("--delete-branches", action="store_true")
    p_gc.set_defaults(func=cmd_gc)

    p_reconcile = subparsers.add_parser("reconcile")
    p_reconcile.add_argument("--apply", action="store_true", help="Write the reconciled outcome")
    p_reconcile.add_argument("--json", action="store_true")
    p_reconcile.set_defaults(func=cmd_reconcile)

    p_unlock = subparsers.add_parser("unlock")
    p_unlock.add_argument(
        "--force",
        action="store_true",
        help=(
            "Clear an alive/unknown owner's expired lock after a missed heartbeat "
            "and the remote is reachable"
        ),
    )
    p_unlock.add_argument("--json", action="store_true")
    p_unlock.set_defaults(func=cmd_unlock)

    p_cancel = subparsers.add_parser("cancel")
    _add_target(p_cancel)
    p_cancel.add_argument("--note", default="")
    p_cancel.add_argument("--json", action="store_true")
    p_cancel.set_defaults(func=cmd_cancel)

    p_dismiss = subparsers.add_parser("dismiss")
    _add_target(p_dismiss, allow_all=True)
    p_dismiss.add_argument(
        "--force",
        action="store_true",
        help="Recovery authority: also dismiss reconcile conflicts whose push may have landed",
    )
    p_dismiss.add_argument("--note", default="")
    p_dismiss.add_argument("--json", action="store_true")
    p_dismiss.set_defaults(func=cmd_dismiss)

    p_verify = subparsers.add_parser("verify")
    p_verify.add_argument("--job", type=int, help="Resolve one job (default: all unresolved)")
    p_verify.add_argument(
        "--ack",
        choices=["succeeded", "failed"],
        help="Mark the result without re-running hooks (for non-repeatable verifies)",
    )
    p_verify.add_argument("--json", action="store_true")
    p_verify.set_defaults(func=cmd_verify)

    p_hub = subparsers.add_parser("hub")
    hub_sub = p_hub.add_subparsers(dest="hub_command", parser_class=parser_class)
    p_hub_add = hub_sub.add_parser("add", help="Register a repo with the hub")
    p_hub_add.add_argument("path", nargs="?", default=".")
    p_hub_add.add_argument(
        "--daemon",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Whether `hub daemon` may sweep this repo (--no-daemon: policy opt-out; "
        "re-run add to flip an existing entry; default for new entries: eligible)",
    )
    p_hub_add.add_argument("--registry", help="Override the hub registry file path")
    p_hub_add.add_argument("--json", action="store_true")
    p_hub_add.set_defaults(func=cmd_hub_add)
    p_hub_remove = hub_sub.add_parser("remove", help="Deregister a repo from the hub")
    p_hub_remove.add_argument("path")
    p_hub_remove.add_argument("--registry", help="Override the hub registry file path")
    p_hub_remove.add_argument("--json", action="store_true")
    p_hub_remove.set_defaults(func=cmd_hub_remove)
    p_hub_status = hub_sub.add_parser(
        "status",
        help="One machine-wide read of every registered repo's queue",
    )
    p_hub_status.add_argument("--registry", help="Override the hub registry file path")
    p_hub_status.add_argument("--json", action="store_true")
    p_hub_status.add_argument(
        "--summary",
        action="store_true",
        help="Emit counts, lock, validated trains, and next action without each repo's history",
    )
    p_hub_status.set_defaults(func=cmd_hub_status)
    p_hub_daemon = hub_sub.add_parser(
        "daemon",
        help="Run the auto-only daemon across every registered repo",
    )
    p_hub_daemon.add_argument("--interval", type=int, default=15)
    p_hub_daemon.add_argument(
        "--concurrency",
        type=int,
        default=1,
        help="Max repos running gates at the same time (default 1: machine-wide serial)",
    )
    p_hub_daemon.add_argument("--once", action="store_true", help="Run one sweep and exit")
    p_hub_daemon.add_argument(
        "--notify",
        action="store_true",
        help="Notify each repo's configured transitions via its optional webhook",
    )
    p_hub_daemon.add_argument("--keep-worktree", action="store_true")
    p_hub_daemon.add_argument("--registry", help="Override the hub registry file path")
    p_hub_daemon.add_argument(
        "--json", action="store_true", help="With --once, print sweep outcomes as JSON"
    )
    p_hub_daemon.set_defaults(func=cmd_hub_daemon)
    return parser


_REMOVED_COMMANDS = {
    "doctor": "mergetrain status --diagnose",
    "recover": "mergetrain reconcile --apply",
    "version": "mergetrain --version",
    "agent-contract": "mergetrain init --refresh-instructions",
}

# The read-only web UI is gone; its state is in these JSON-first commands.
_REMOVED_WEB_UI = {
    "dashboard": (
        "the web dashboard was removed; use 'mergetrain status' "
        "(--json for machines) or 'mergetrain events --follow'"
    ),
    "hub": (
        "the web hub that 'mergetrain hub' served was removed; use "
        "'mergetrain hub status' (--json for machines)"
    ),
}

_REMOVED_ENQUEUE_FLAGS = {
    "--base-sha",
    "--head-sha",
    "--capture-sha",
    "--no-ready-check",
    "--allow-dirty",
    "--allow-branch-mismatch",
    "--allow-duplicate",
}


def _command_index(argv: Sequence[str]) -> int | None:
    index = 0
    while index < len(argv):
        value = argv[index]
        if value in GLOBAL_OPTIONS_WITH_VALUES:
            index += 2
            continue
        if value == "--version":
            return None
        if value.startswith("-"):
            index += 1
            continue
        return index
    return None


def _command_token(argv: Sequence[str]) -> str | None:
    index = _command_index(argv)
    return None if index is None else argv[index]


def _serves_web_hub(argv: Sequence[str]) -> bool:
    """Whether `hub` names no subcommand, which is how it served the web hub."""

    start = _command_index(argv)
    rest = list(argv[start + 1 :]) if start is not None else []
    if {"-h", "--help"}.intersection(rest):
        return False
    index = 0
    while index < len(rest):
        if rest[index] in {"--host", "--port", "--registry"}:
            index += 2
            continue
        if not rest[index].startswith("-"):
            # A subcommand, valid or not, is argparse's to judge.
            return False
        index += 1
    return True


def _migration_error(raw: Sequence[str], normalized: Sequence[str]) -> str | None:
    command = _command_token(normalized)
    if command == "dashboard" or (command == "hub" and _serves_web_hub(normalized)):
        return _REMOVED_WEB_UI[command]
    if command in _REMOVED_COMMANDS:
        return f"v3 removed '{command}'; use {_REMOVED_COMMANDS[command]}"
    if command in {"run-batch", "run-next"}:
        replacement = "mergetrain deploy" if "--deploy" in raw else "mergetrain validate"
        return f"v3 removed '{command}'; use {replacement}"
    # A v2 script may spell an option with its value as --base-sha=<sha>.
    removed_enqueue = sorted(
        flag
        for flag in _REMOVED_ENQUEUE_FLAGS
        if any(token == flag or token.startswith(f"{flag}=") for token in raw)
    )
    if command == "enqueue" and removed_enqueue:
        return (
            f"v3 removed enqueue option {removed_enqueue[0]}; exact SHAs and "
            "readiness are always verified"
        )
    removed_deploy = {
        "--preview": "run 'mergetrain deploy --json' to obtain a non-pushing plan",
        "--reuse-validated": "configure deploy.reuse.enabled instead",
    }
    if command == "deploy":
        for option, replacement in removed_deploy.items():
            if option in raw:
                return f"v3 removed deploy option {option}; {replacement}"
    return None


def _escape_what_the_console_cannot_show() -> None:
    # Human output (task text, the arrow in `stats`) must not crash on a
    # stdout or stderr whose code page lacks a character; JSON has its own
    # fallback in cli_support.
    for stream in (sys.stdout, sys.stderr):
        encoding = str(getattr(stream, "encoding", "") or "").lower().replace("-", "")
        reconfigure = getattr(stream, "reconfigure", None)
        if encoding and encoding != "utf8" and reconfigure is not None:
            with suppress(ValueError, OSError):
                reconfigure(errors="backslashreplace")


def main(argv: Sequence[str] | None = None) -> int:
    _escape_what_the_console_cannot_show()
    raw = list(sys.argv[1:] if argv is None else argv)
    options = raw[: raw.index("--")] if "--" in raw else raw
    json_output = "--json" in options
    jsonl_output = "--jsonl" in options
    normalized = normalize_global_options(raw)
    migration_error = _migration_error(raw, normalized)
    if migration_error:
        if json_output:
            dump_json(_error_payload("removed_interface", migration_error))
        else:
            print(f"mergetrain: {migration_error}", file=sys.stderr)
        return 2
    parser = build_parser(structured_errors=json_output or jsonl_output)
    try:
        args = parser.parse_args(normalized)
    except argparse.ArgumentError as exc:
        payload = _error_payload("queue_error", redact_secrets(_public_command_error(str(exc))))
        if json_output:
            dump_json(payload)
        else:
            _dump_jsonl(
                {"type": "stream_start", "contract_version": CONTRACT_VERSION, "after_event_id": 0}
            )
            _dump_jsonl(
                {
                    "type": "stream_end",
                    "reason": "error",
                    "exit_code": 2,
                    "ok": False,
                    "error": payload["error"],
                }
            )
        return 2
    if not hasattr(args, "func"):
        parser.print_help(sys.stderr)
        return 2
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        # Route through the single builder so Ctrl-C emits the same
        # {code,message,retryable} shape as every other failure — a consumer
        # doing resp["error"]["retryable"] must not KeyError on interrupt.
        error_payload = _error_payload("interrupted", "interrupted", retryable=False)
        reason, exit_code, text = "interrupted", 130, "mergetrain: interrupted"
    except (MergetrainError, CommandFailed, ConfigError, QueueError, OSError, sqlite3.Error) as exc:
        # A path of the wrong kind, such as a --worktree that is a file or a
        # --db that is a directory, fails in the operating system or SQLite
        # rather than in mergetrain. It still answers in the one failure shape.
        # SQLite contention outside the queue's write transaction still asks
        # for a retry, as QueueBusy does inside it.
        if isinstance(exc, sqlite3.OperationalError) and is_busy(exc):
            exc = QueueBusy(f"queue database is busy: {exc}")
        elif not isinstance(exc, MergetrainError):
            exc = MergetrainError(str(exc))
        code = "".join(
            [f"_{char.lower()}" if char.isupper() else char for char in type(exc).__name__]
        ).lstrip("_")
        error_payload = _error_payload(
            code,
            str(exc),
            retryable=type(exc).__name__ in {"LockHeld", "LostLease", "QueueBusy"},
        )
        if isinstance(exc, DuplicateActiveBranch) and exc.existing_job_id is not None:
            error_payload["existing_job_id"] = exc.existing_job_id
        reason, exit_code, text = "error", 1, f"mergetrain: error: {exc}"
    if getattr(args, "json", False):
        dump_json(error_payload)
    elif getattr(args, "jsonl", False):
        _dump_jsonl(
            {
                "type": "stream_end",
                "reason": reason,
                "exit_code": exit_code,
                "ok": False,
                "error": error_payload["error"],
            }
        )
    else:
        print(text, file=sys.stderr)
    return exit_code


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
