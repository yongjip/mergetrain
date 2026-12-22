"""Configuration loading for mergetrain.

Project policy is parsed with PyYAML's safe loader and then validated into the
typed runtime configuration below.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

import yaml
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from .errors import ConfigError
from .path_gates import validate_gate_path_pattern

DEFAULT_CONFIG_NAME = ".mergetrain.yaml"

# Schema version of `.mergetrain.yaml` (issue #44). A file with no `version:`
# key is treated as version 1 (every file written before versioning existed).
# Mirrors persistence.schema.SCHEMA_VERSION / registry.REGISTRY_VERSION: one integer per
# artifact, forward-only. Enforcement of a too-new config is command-scoped
# (the deploy/enqueue path fails closed; recovery and read-only commands stay
# permissive) — not done inside load_config, so a version mismatch after a
# rollback can never lock an operator out of crash recovery.
CONFIG_VERSION = 2
NOTIFY_TRANSITIONS = ("landed", "blocked", "needs_reconcile", "daemon_paused")
BUILTIN_DIFF_CHECK_NAME = "diff-check"
BUILTIN_DIFF_CHECK_TEMPLATE = "git diff --check ${integration_ref}..HEAD"
# How a gate runs within the plan; verify hooks and fingerprints have none.
_GATE_EXECUTION_FIELDS = ("parallel_group", "needs", "workers", "timeout_seconds", "cache_inputs", "memory_mb")


@dataclass(frozen=True, slots=True)
class ProjectConfig:
    name: str


@dataclass(frozen=True, slots=True)
class ValidationWorkspaceConfig:
    mode: str = "ephemeral"
    cache_key: str = ""
    cache_paths: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class StateConfig:
    db: Path
    logs: Path
    worktree_root: Path
    validation_workspace: ValidationWorkspaceConfig = ValidationWorkspaceConfig()


@dataclass(frozen=True, slots=True)
class GitConfig:
    remote: str = "origin"
    integration_branch: str = "main"
    push_refs: tuple[str, ...] = ("main",)

    @property
    def integration_ref(self) -> str:
        """The name people and payloads see; never hand it to Git to resolve."""

        return f"{self.remote}/{self.integration_branch}"

    @property
    def integration_tracking_ref(self) -> str:
        """The remote-tracking ref Git resolves for the integration base.

        Git resolves the short ``origin/main`` to a tag or local branch of that
        name before the remote-tracking ref, so anyone able to push such a tag
        could choose the commit a train is built on.
        """

        return f"refs/remotes/{self.remote}/{self.integration_branch}"


@dataclass(frozen=True, slots=True)
class QueueConfig:
    lock_ttl_minutes: int = 30
    daemon_interval_seconds: int = 15
    heartbeat_interval_seconds: int = 10
    command_timeout_seconds: int = 3600
    processing: str = "batch"
    lookahead: bool = False
    validation_slots: int = 2


@dataclass(frozen=True, slots=True)
class NotifyConfig:
    webhook_url: str = ""
    transitions: tuple[str, ...] = NOTIFY_TRANSITIONS
    timeout_seconds: int = 10

    def to_dict(self) -> dict[str, Any]:
        # A webhook commonly embeds a secret token. Observation surfaces only
        # reveal whether one is configured, never the credential-bearing URL.
        return {
            "webhook_configured": bool(self.webhook_url),
            "transitions": list(self.transitions),
            "timeout_seconds": self.timeout_seconds,
        }


@dataclass(frozen=True, slots=True)
class GateConfig:
    name: str
    run: str
    always_rerun_on_deploy: bool = False
    paths: tuple[str, ...] = ()
    parallel_group: str = ""
    needs: tuple[str, ...] = ()
    workers: int = 1
    timeout_seconds: int | None = None
    cache_inputs: tuple[str, ...] = ()
    memory_mb: int = 0


@dataclass(frozen=True, slots=True)
class GateParallelismConfig:
    """Resource ceiling for configured pre-push gates.

    ``max_workers=1`` deliberately preserves the historical sequential
    execution model. A gate's ``workers`` value is a resource weight, not a
    request to create that many processes; the gate command remains responsible
    for its own internal worker pool.
    """

    max_workers: int = 1
    timeout_seconds: int | None = None
    total_workers: int = 0
    memory_mb: int = 0


@dataclass(frozen=True, slots=True)
class ReuseConfig:
    enabled: bool = False
    max_age_minutes: int = 60
    on_mismatch: str = "rerun"
    fingerprints: tuple[GateConfig, ...] = ()


@dataclass(frozen=True, slots=True)
class DeployConfig:
    verify: tuple[GateConfig, ...] = ()
    reuse: ReuseConfig = ReuseConfig()


@dataclass(frozen=True, slots=True)
class PathPolicy:
    branches: tuple[str, ...]
    allow: tuple[str, ...]
    deny: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MergetrainConfig:
    project: ProjectConfig
    state: StateConfig
    git: GitConfig
    queue: QueueConfig
    gates: tuple[GateConfig, ...]
    gate_parallelism: GateParallelismConfig
    deploy: DeployConfig
    repo: Path
    config_path: Path
    config_exists: bool
    notify: NotifyConfig = NotifyConfig()
    config_version: int = CONFIG_VERSION
    path_policies: tuple[PathPolicy, ...] = ()

    @property
    def validation_worktree_path(self) -> Path:
        return self.state.worktree_root / f"{self.project.name}-validation-workspace"

    @property
    def validation_workspace_marker(self) -> Path:
        """Where the persistent validation workspace records its cache identity."""

        return self.state.worktree_root / f".{self.project.name}-validation-workspace.json"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if self.path_policies:
            data["path_policies"] = [
                {key: list(patterns) for key, patterns in asdict(rule).items() if patterns}
                for rule in self.path_policies
            ]
        else:
            data.pop("path_policies")
        if self.queue.validation_slots == 2:
            data["queue"].pop("validation_slots")
        for key in ("total_workers", "memory_mb"):
            if not data["gate_parallelism"][key]:
                data["gate_parallelism"].pop(key)
        workspace = data["state"].pop("validation_workspace")
        data["state"] = {key: str(value) for key, value in data["state"].items()}
        workspace["cache_paths"] = list(workspace["cache_paths"])
        workspace["path"] = str(self.validation_worktree_path)
        data["state"]["validation_workspace"] = workspace
        data["repo"] = str(self.repo)
        data["config_path"] = str(self.config_path)
        data["git"]["integration_ref"] = self.git.integration_ref
        data["notify"] = self.notify.to_dict()
        for gate in data["gates"]:
            paths = gate.get("paths", ())
            if paths:
                gate["paths"] = list(paths)
            else:
                gate.pop("paths", None)
            if not gate.get("memory_mb"):
                gate.pop("memory_mb", None)
            if gate.get("cache_inputs"):
                gate["cache_inputs"] = list(gate["cache_inputs"])
            else:
                gate.pop("cache_inputs", None)
            needs = gate.get("needs", ())
            if needs:
                gate["needs"] = list(needs)
            else:
                gate.pop("needs", None)
            if not gate.get("parallel_group"):
                gate.pop("parallel_group", None)
            if gate.get("workers") == 1:
                gate.pop("workers", None)
            if gate.get("timeout_seconds") is None:
                gate.pop("timeout_seconds", None)
        for gate in (*data["deploy"]["verify"], *data["deploy"]["reuse"]["fingerprints"]):
            for field in ("paths", *_GATE_EXECUTION_FIELDS):
                gate.pop(field, None)
        return data


def is_redundant_builtin_diff_check(
    gate: GateConfig,
    *,
    integration_ref: str,
) -> bool:
    """Return whether a configured gate exactly repeats the built-in check.

    Keep the raw configuration visible for diagnostics, but remove this one
    historical default from the effective plan. Customized gates that merely
    reuse the name remain configured work and are never discarded implicitly.
    """

    if (
        gate.name != BUILTIN_DIFF_CHECK_NAME
        or gate.always_rerun_on_deploy
        or gate.paths
        or gate.parallel_group
        or gate.needs
        or gate.workers != 1
        or gate.timeout_seconds is not None
    ):
        return False
    expanded = gate.run.replace("${integration_ref}", integration_ref)
    expected = BUILTIN_DIFF_CHECK_TEMPLATE.replace("${integration_ref}", integration_ref)
    try:
        return shlex.split(expanded) == shlex.split(expected)
    except ValueError:
        return False


def effective_gates(config: MergetrainConfig) -> tuple[GateConfig, ...]:
    """Configured gates after removing an exact built-in duplicate."""

    return tuple(
        gate
        for gate in config.gates
        if not is_redundant_builtin_diff_check(
            gate,
            integration_ref=config.git.integration_ref,
        )
    )


def gate_policy_warnings(config: MergetrainConfig) -> list[dict[str, str]]:
    """Explain a valid but intentionally minimal pre-push policy."""

    if effective_gates(config):
        return []
    return [
        {
            "code": "no_configured_gates",
            "severity": "warning",
            "summary": (
                "No project gates are configured; deploy runs only the built-in "
                "diff integrity check before push."
            ),
        }
    ]


_LEGACY_YAML_BOOLEAN = re.compile(r"^(?:yes|no|on|off)$", re.IGNORECASE)
# Prefixed and leading-zero integers, with the '_' separators YAML 1.1 allows,
# and its base-60 integers such as 1:30.
_AMBIGUOUS_YAML_INTEGER = re.compile(
    r"^[+-]?(?:0[xX][0-9a-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+|0[0-9_]+"
    r"|[1-9][0-9_]*(?::[0-5]?[0-9])+)$"
)


def _invalid_yaml(exc: Exception) -> ConfigError:
    """Say what is wrong with the YAML, and where, without quoting it.

    PyYAML's own message quotes the text around the error, and that line can
    be the secret ``notify.webhook_url``.
    """

    if isinstance(exc, yaml.MarkedYAMLError):
        mark = exc.problem_mark or exc.context_mark
        where = f" (line {mark.line + 1}, column {mark.column + 1})" if mark else ""
        problem = "; ".join(part for part in (exc.context, exc.problem) if part)
        return ConfigError(f"invalid YAML: {problem}{where}")
    return ConfigError(f"invalid YAML: {exc}")


def _validate_yaml_text(text: str) -> None:
    """Reject legacy YAML scalars that are unsafe in operator policy.

    PyYAML follows YAML 1.1 scalar rules, where values such as ``no`` and
    ``010`` can become booleans or non-decimal integers. A deploy configuration
    must make those meanings explicit; quoting preserves the string form.
    """

    for raw in text.splitlines():
        leading = raw[: len(raw) - len(raw.lstrip(" \t"))]
        if "\t" in leading:
            raise ConfigError("tab indentation is unsupported; use spaces")
    try:
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError as exc:
        raise _invalid_yaml(exc) from exc

    seen: set[int] = set()

    def validate_node(node: Node) -> None:
        identity = id(node)
        if identity in seen:
            return
        seen.add(identity)
        if isinstance(node, ScalarNode) and node.style is None:
            if _LEGACY_YAML_BOOLEAN.fullmatch(node.value):
                raise ConfigError("ambiguous YAML boolean; use true/false or quote it as a string")
            if _AMBIGUOUS_YAML_INTEGER.fullmatch(node.value):
                raise ConfigError(
                    "ambiguous YAML integer; use an unprefixed decimal value or quote it"
                )
            return
        if isinstance(node, SequenceNode):
            for child in node.value:
                validate_node(child)
            return
        if isinstance(node, MappingNode):
            # Mapping keys name schema fields and were never scalar-validated;
            # preserve that compatibility while checking every nested value.
            # PyYAML keeps the last of repeated keys, so a second `run` would
            # silently replace the first; refuse it instead.
            keys: set[tuple[str, str]] = set()
            for key, value in node.value:
                if isinstance(key, ScalarNode):
                    if (key.tag, key.value) in keys:
                        raise ConfigError(
                            f"duplicate YAML key {key.value!r} on line "
                            f"{key.start_mark.line + 1}"
                        )
                    keys.add((key.tag, key.value))
                validate_node(value)

    if root is not None:
        validate_node(root)


def load_yaml(text: str) -> dict[str, Any]:
    _validate_yaml_text(text)
    try:
        loaded = yaml.safe_load(text) or {}
    except (yaml.YAMLError, ValueError) as exc:
        # PyYAML raises ValueError for a value it recognizes but cannot build,
        # such as the date 2026-13-45.
        raise _invalid_yaml(exc) from exc
    if not isinstance(loaded, dict):
        raise ConfigError("top-level YAML value must be a mapping")
    return loaded


def default_config_dict(project_name: str = "example-app") -> dict[str, Any]:
    return {
        "version": CONFIG_VERSION,
        "project": {"name": project_name},
        "state": {
            "db": ".mergetrain/queue.sqlite",
            "logs": ".mergetrain/logs",
            "worktree_root": ".mergetrain/worktrees",
            "validation_workspace": {
                "mode": "ephemeral",
                "cache_key": "",
                "cache_paths": [],
            },
        },
        "git": {"remote": "origin", "integration_branch": "main", "push_refs": ["main"]},
        "queue": {
            "lock_ttl_minutes": 30,
            "daemon_interval_seconds": 15,
            "heartbeat_interval_seconds": 10,
            "command_timeout_seconds": 3600,
        },
        "notify": {
            "webhook_url": "",
            "transitions": list(NOTIFY_TRANSITIONS),
            "timeout_seconds": 10,
        },
        "gate_parallelism": {"max_workers": 1},
        "gates": [],
        "deploy": {"verify": []},
    }


def _yaml_string(value: str) -> str:
    """``value`` as a YAML scalar that loads back as the same string.

    A directory name such as ``2048``, ``no``, or ``@scope`` is not a string,
    or not YAML at all, when it is written unquoted.
    """

    try:
        if load_yaml(f"value: {value}\n") == {"value": value}:
            return value
    except ConfigError:
        pass
    return yaml.safe_dump(
        value, default_style='"', allow_unicode=True, width=float("inf")
    ).rstrip("\n")


def render_default_config(project_name: str = "example-app") -> str:
    return f"""version: {CONFIG_VERSION}

project:
  name: {_yaml_string(project_name)}

gates: []
"""


def _as_mapping(data: dict[str, Any], key: str, *, label: str = "") -> dict[str, Any]:
    """Return ``data[key]``, ``{}`` when absent or null; ``label`` names it in errors."""

    value = data.get(key, {})
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ConfigError(f"{label or key} must be a mapping")
    return value


def _patterns(value: Any, label: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise ConfigError(f"{label} must be a non-empty list")
    patterns: list[str] = []
    for index, pattern in enumerate(value):
        if not isinstance(pattern, str):
            raise ConfigError(f"{label}[{index}] must be a string")
        try:
            patterns.append(validate_gate_path_pattern(pattern))
        except ValueError as exc:
            raise ConfigError(f"{label}[{index}] {exc}") from exc
    if len(set(patterns)) != len(patterns):
        raise ConfigError(f"{label} must not contain duplicates")
    return tuple(patterns)


def _path_policies(value: Any) -> tuple[PathPolicy, ...]:
    if not isinstance(value, list):
        raise ConfigError("path_policies must be a list")
    policies = []
    for index, rule in enumerate(value):
        label = f"path_policies[{index}]"
        if not isinstance(rule, dict) or rule.keys() - {"branches", "allow", "deny"}:
            raise ConfigError(f"{label} must be a mapping with only branches, allow and deny")
        if "allow" not in rule and "deny" not in rule:
            raise ConfigError(f"{label} requires allow or deny")
        policies.append(PathPolicy(
            branches=_patterns(rule.get("branches"), f"{label}.branches"),
            allow=_patterns(rule["allow"], f"{label}.allow") if "allow" in rule else (),
            deny=_patterns(rule["deny"], f"{label}.deny") if "deny" in rule else (),
        ))
    return tuple(policies)


def _as_gate_list(
    value: Any,
    *,
    key: str,
    allow_paths: bool = False,
    allow_parallel: bool = False,
) -> tuple[GateConfig, ...]:
    if value in (None, {}):
        return ()
    if not isinstance(value, list):
        raise ConfigError(f"{key} must be a list")
    gates: list[GateConfig] = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise ConfigError(f"{key}[{index}] must be a mapping")
        name_value = item.get("name", "")
        run_value = item.get("run", "")
        if not isinstance(name_value, str) or not isinstance(run_value, str):
            raise ConfigError(f"{key}[{index}] name and run must be strings")
        name = name_value.strip()
        run = run_value.strip()
        if not name or not run:
            raise ConfigError(f"{key}[{index}] requires name and run")
        always_rerun = item.get("always_rerun_on_deploy", False)
        if not isinstance(always_rerun, bool):
            raise ConfigError(f"{key}[{index}].always_rerun_on_deploy must be true or false")
        raw_paths = item.get("paths")
        paths: tuple[str, ...] = ()
        if raw_paths is not None:
            if not allow_paths:
                raise ConfigError(f"{key}[{index}].paths is unsupported")
            paths = _patterns(raw_paths, f"{key}[{index}].paths")
        parallel_group = ""
        needs: tuple[str, ...] = ()
        workers = 1
        timeout_seconds: int | None = None
        configured_execution_fields = set(_GATE_EXECUTION_FIELDS).intersection(item)
        if configured_execution_fields and not allow_parallel:
            field = sorted(configured_execution_fields)[0]
            raise ConfigError(f"{key}[{index}].{field} is unsupported")
        if allow_parallel:
            raw_group = item.get("parallel_group", "")
            if not isinstance(raw_group, str):
                raise ConfigError(f"{key}[{index}].parallel_group must be a string")
            parallel_group = raw_group.strip()
            if "parallel_group" in item and not parallel_group:
                raise ConfigError(f"{key}[{index}].parallel_group must be a non-empty string")
            raw_needs = item.get("needs")
            if raw_needs is not None:
                if not isinstance(raw_needs, list) or not raw_needs:
                    raise ConfigError(f"{key}[{index}].needs must be a non-empty list")
                parsed_needs = [
                    _nonempty_string(
                        dependency,
                        key=f"{key}[{index}].needs[{dependency_index}]",
                    )
                    for dependency_index, dependency in enumerate(raw_needs)
                ]
                if len(set(parsed_needs)) != len(parsed_needs):
                    raise ConfigError(f"{key}[{index}].needs must not contain duplicates")
                needs = tuple(parsed_needs)
            workers = _positive_int(item.get("workers", 1), key=f"{key}[{index}].workers")
            raw_timeout = item.get("timeout_seconds")
            if raw_timeout is not None:
                timeout_seconds = _positive_int(raw_timeout, key=f"{key}[{index}].timeout_seconds")
        inputs = item.get("cache_inputs", [])
        if "cache_inputs" in item:
            label = f"{key}[{index}].cache_inputs"
            if (
                always_rerun
                or name == BUILTIN_DIFF_CHECK_NAME
                or "${integration_ref}" in run
                or "MERGETRAIN_INTEGRATION_REF" in run
            ):
                raise ConfigError(f"{label} cannot cache a mandatory or base-dependent check")
            if not isinstance(inputs, list) or not inputs:
                raise ConfigError(f"{label} must be a non-empty list")
            for entry in inputs:
                if entry == ".":
                    continue
                if not isinstance(entry, str) or any(c in entry for c in "*?[]\n\r"):
                    raise ConfigError(f"{label} requires literal paths")
                try:
                    validate_gate_path_pattern(entry)
                except ValueError as exc:
                    raise ConfigError(f"{label} {exc}") from exc
            if len(set(inputs)) != len(inputs) or ("." in inputs and len(inputs) > 1):
                raise ConfigError(f"{label} requires unique paths or '.' alone")
        gates.append(
            GateConfig(
                name=name,
                run=run,
                always_rerun_on_deploy=always_rerun,
                paths=paths,
                cache_inputs=tuple(inputs),
                memory_mb=_positive_int(item["memory_mb"], key=f"{key}[{index}].memory_mb")
                if "memory_mb" in item else 0,
                parallel_group=parallel_group,
                needs=needs,
                workers=workers,
                timeout_seconds=timeout_seconds,
            )
        )
    return tuple(gates)


def _nonempty_string(value: Any, *, key: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{key} must be a non-empty string")
    return value.strip()


def _push_refs(value: Any) -> tuple[str, ...]:
    items = [value] if isinstance(value, str) else value
    if not isinstance(items, list) or not items:
        raise ConfigError("git.push_refs must contain at least one ref")
    refs: list[str] = []
    for index, item in enumerate(items):
        refs.append(_nonempty_string(item, key=f"git.push_refs[{index}]"))
    if len(set(refs)) != len(refs):
        raise ConfigError("git.push_refs must not contain duplicates")
    return tuple(refs)


def _positive_int(value: Any, *, key: str) -> int:
    if isinstance(value, bool):
        raise ConfigError(f"{key} must be a positive integer")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and value.strip().isdecimal():
        parsed = int(value.strip())
    else:
        raise ConfigError(f"{key} must be a positive integer")
    if parsed <= 0:
        raise ConfigError(f"{key} must be a positive integer")
    return parsed


def _boolean(value: Any, *, key: str) -> bool:
    if not isinstance(value, bool):
        raise ConfigError(f"{key} must be true or false")
    return value


def _validation_cache_path(value: Any, *, key: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{key} must be a non-empty directory path")
    path = value.strip()
    pure = PurePosixPath(path)
    if (
        "\\" in path
        or pure.is_absolute()
        or path.endswith("/")
        or any(part in {"", ".", "..", ".git"} for part in pure.parts)
        or re.match(r"^[A-Za-z]:", path)
    ):
        raise ConfigError(f"{key} must be a normalized repository-relative POSIX directory path")
    if any(character in path for character in "*?["):
        raise ConfigError(f"{key} does not support glob patterns")
    return pure.as_posix()


def _shared_state_root(repo: Path) -> Path:
    """Return the control checkout shared by standard linked worktrees.

    A linked worktree stores a ``.git`` file that points at
    ``<common>/.git/worktrees/<name>``. Its ``commondir`` file points back to
    the control checkout's ``.git`` directory. Resolve only that standard
    shape; malformed metadata, submodules, bare repositories, and ordinary
    directories retain the historical repository-relative behavior.
    """

    git_file = repo / ".git"
    if not git_file.is_file():
        return repo
    try:
        marker = git_file.read_text(encoding="utf-8").strip()
        if not marker.startswith("gitdir:"):
            return repo
        git_dir = Path(marker.removeprefix("gitdir:").strip()).expanduser()
        if not git_dir.is_absolute():
            git_dir = repo / git_dir
        git_dir = git_dir.resolve()
        common_value = (git_dir / "commondir").read_text(encoding="utf-8").strip()
        common_git_dir = Path(common_value).expanduser()
        if not common_git_dir.is_absolute():
            common_git_dir = git_dir / common_git_dir
        common_git_dir = common_git_dir.resolve()
    except (OSError, UnicodeError):
        return repo
    if (
        common_git_dir.name != ".git"
        or not common_git_dir.is_dir()
        or git_dir.parent.parent != common_git_dir
    ):
        return repo
    return common_git_dir.parent.resolve()


def shared_state_root(repo: str | Path) -> Path:
    """The checkout whose ``.mergetrain`` state ``repo`` shares.

    A linked worktree resolves to its control checkout, so every worktree of
    one repository reaches the same queue; anything else is its own root.
    """

    return _shared_state_root(configured_checkout(repo))


def configured_checkout(repo: str | Path) -> Path:
    """The top of the configured checkout ``repo`` lies in, or ``repo`` itself.

    Run from a subdirectory of a configured repository, mergetrain looked for
    its config and queue in that subdirectory, reported the repository
    unconfigured, and recommended an ``init`` that would start a second queue.
    A directory with its own ``.git`` or config is taken as given, and so is
    one inside a checkout that mergetrain is not configured in.
    """

    path = Path(repo).expanduser().resolve()
    if (path / ".git").exists() or (path / DEFAULT_CONFIG_NAME).exists():
        return path
    for parent in path.parents:
        if (parent / ".git").exists():
            configured = (_shared_state_root(parent) / DEFAULT_CONFIG_NAME).exists()
            return parent if configured else path
    return path


def _config_file(config_path: str | Path | None, *, repo_path: Path, state_root: Path) -> Path:
    # The policy lives where the queue lives. A linked task worktree shares the
    # control checkout's queue, so a runner started there must not validate or
    # deploy that queue with the task branch's own .mergetrain.yaml, committed
    # or not. The worktree stays the repository and branch identity.
    path = Path(config_path).expanduser() if config_path else state_root / DEFAULT_CONFIG_NAME
    if not path.is_absolute():
        path = (repo_path / path).resolve()
    return path


def config_file_path(config_path: str | Path | None, repo: str | Path | None = None) -> Path:
    """The file ``load_config`` reads for the same ``--config`` and ``--repo``."""

    repo_path = configured_checkout(repo or Path.cwd())
    return _config_file(config_path, repo_path=repo_path, state_root=_shared_state_root(repo_path))


def _resolve_path(repo: Path, value: Any, default: str, *, key: str) -> Path:
    if value is None:
        raw = default
    elif isinstance(value, (str, Path)):
        raw = str(value)
    else:
        raise ConfigError(f"{key} must be a path string")
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = repo / path
    return path.resolve()


def load_config(
    *,
    config_path: str | Path | None = None,
    repo: str | Path | None = None,
    db_override: str | Path | None = None,
) -> MergetrainConfig:
    repo_path = configured_checkout(repo or Path.cwd())
    state_root = _shared_state_root(repo_path)
    path = _config_file(config_path, repo_path=repo_path, state_root=state_root)
    exists = path.exists()
    if exists:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ConfigError(f"cannot read {path}: {exc.strerror or exc}") from exc
        except UnicodeError as exc:
            raise ConfigError(f"cannot read {path}: it is not UTF-8 text") from exc
        data = load_yaml(text)
    else:
        data = default_config_dict(state_root.name or "example-app")

    config_version, data = _read_config_version(data)

    project_data = _as_mapping(data, "project")
    project_name_value = project_data.get("name")
    project_name = (
        (state_root.name or "example-app")
        if project_name_value is None
        else _nonempty_string(project_name_value, key="project.name")
    )

    state_data = _as_mapping(data, "state")
    db_value = db_override if db_override is not None else state_data.get("db")
    workspace_data = _as_mapping(
        state_data, "validation_workspace", label="state.validation_workspace"
    )
    workspace_mode = str(workspace_data.get("mode", "ephemeral")).strip()
    if workspace_mode not in {"ephemeral", "persistent"}:
        raise ConfigError("state.validation_workspace.mode must be 'ephemeral' or 'persistent'")
    cache_key_value = workspace_data.get("cache_key", "")
    if not isinstance(cache_key_value, str):
        raise ConfigError("state.validation_workspace.cache_key must be a string")
    cache_key = cache_key_value.strip()
    cache_paths_value = workspace_data.get("cache_paths", [])
    if not isinstance(cache_paths_value, list):
        raise ConfigError("state.validation_workspace.cache_paths must be a list")
    cache_paths = tuple(
        _validation_cache_path(value, key=f"state.validation_workspace.cache_paths[{index}]")
        for index, value in enumerate(cache_paths_value)
    )
    if len(set(cache_paths)) != len(cache_paths):
        raise ConfigError("state.validation_workspace.cache_paths must not contain duplicates")
    if workspace_mode == "persistent":
        if not cache_key:
            raise ConfigError("state.validation_workspace.cache_key is required in persistent mode")
        if not cache_paths:
            raise ConfigError(
                "state.validation_workspace.cache_paths must not be empty in persistent mode"
            )
    state = StateConfig(
        db=_resolve_path(
            repo_path if db_override is not None else state_root,
            db_value,
            ".mergetrain/queue.sqlite",
            key="state.db",
        ),
        logs=_resolve_path(
            state_root,
            state_data.get("logs"),
            ".mergetrain/logs",
            key="state.logs",
        ),
        worktree_root=_resolve_path(
            state_root,
            state_data.get("worktree_root"),
            ".mergetrain/worktrees",
            key="state.worktree_root",
        ),
        validation_workspace=ValidationWorkspaceConfig(
            mode=workspace_mode,
            cache_key=cache_key,
            cache_paths=cache_paths,
        ),
    )

    git_data = _as_mapping(data, "git")
    integration_branch = _nonempty_string(
        git_data.get("integration_branch", "main"), key="git.integration_branch"
    )
    push_refs = (
        _push_refs(git_data["push_refs"]) if "push_refs" in git_data else (integration_branch,)
    )
    git = GitConfig(
        remote=_nonempty_string(git_data.get("remote", "origin"), key="git.remote"),
        integration_branch=integration_branch,
        push_refs=push_refs,
    )

    queue_data = _as_mapping(data, "queue")
    lock_ttl_minutes = _positive_int(
        queue_data.get("lock_ttl_minutes", 30), key="queue.lock_ttl_minutes"
    )
    heartbeat_interval_seconds = _positive_int(
        queue_data.get("heartbeat_interval_seconds", 10),
        key="queue.heartbeat_interval_seconds",
    )
    if heartbeat_interval_seconds >= lock_ttl_minutes * 60:
        raise ConfigError(
            "queue.heartbeat_interval_seconds must be shorter than queue.lock_ttl_minutes"
        )
    processing = queue_data.get("processing", "batch")
    if not isinstance(processing, str) or processing not in {"batch", "ordered"}:
        raise ConfigError("queue.processing must be 'batch' or 'ordered'")
    slots = _positive_int(queue_data.get("validation_slots", 2), key="queue.validation_slots")
    if not 2 <= slots <= 8 or ("validation_slots" in queue_data and not queue_data.get("lookahead")):
        raise ConfigError("queue.validation_slots requires lookahead and a value from 2 to 8")
    queue = QueueConfig(
        validation_slots=slots,
        lock_ttl_minutes=lock_ttl_minutes,
        daemon_interval_seconds=_positive_int(
            queue_data.get("daemon_interval_seconds", 15),
            key="queue.daemon_interval_seconds",
        ),
        heartbeat_interval_seconds=heartbeat_interval_seconds,
        command_timeout_seconds=_positive_int(
            queue_data.get("command_timeout_seconds", 3600),
            key="queue.command_timeout_seconds",
        ),
        processing=processing,
        lookahead=_boolean(queue_data.get("lookahead", False), key="queue.lookahead"),
    )

    notify_data = _as_mapping(data, "notify")
    webhook_value = notify_data.get("webhook_url", "")
    if webhook_value is None:
        webhook_url = ""
    elif isinstance(webhook_value, str):
        webhook_url = webhook_value.strip()
    else:
        raise ConfigError("notify.webhook_url must be a string")
    if webhook_url:
        try:
            parsed_webhook = urlsplit(webhook_url)
        except ValueError as exc:
            # An unbalanced '[' of an IPv6 host does not parse at all.
            raise ConfigError("notify.webhook_url must be an http or https URL") from exc
        if parsed_webhook.scheme not in {"http", "https"} or not parsed_webhook.hostname:
            raise ConfigError("notify.webhook_url must be an http or https URL")
        if "@" in parsed_webhook.netloc:
            # urllib would not send them: it resolves them as part of the host.
            raise ConfigError(
                "notify.webhook_url must not contain user:password@ credentials; "
                "the webhook is sent without HTTP authentication"
            )
    transitions_value = notify_data.get("transitions", list(NOTIFY_TRANSITIONS))
    if not isinstance(transitions_value, list):
        raise ConfigError("notify.transitions must be a list")
    transitions: list[str] = []
    for index, value in enumerate(transitions_value):
        transition = _nonempty_string(value, key=f"notify.transitions[{index}]")
        if transition not in NOTIFY_TRANSITIONS:
            allowed = ", ".join(NOTIFY_TRANSITIONS)
            raise ConfigError(f"notify.transitions[{index}] must be one of: {allowed}")
        if transition not in transitions:
            transitions.append(transition)
    notify = NotifyConfig(
        webhook_url=webhook_url,
        transitions=tuple(transitions),
        timeout_seconds=_positive_int(
            notify_data.get("timeout_seconds", 10),
            key="notify.timeout_seconds",
        ),
    )

    gate_parallelism_data = _as_mapping(data, "gate_parallelism")
    raw_gate_plan_timeout = gate_parallelism_data.get("timeout_seconds")
    def budget(name: str) -> int:
        if name not in gate_parallelism_data:
            return 0
        return _positive_int(gate_parallelism_data[name], key=f"gate_parallelism.{name}")

    gate_parallelism = GateParallelismConfig(
        total_workers=budget("total_workers"),
        memory_mb=budget("memory_mb"),
        max_workers=_positive_int(
            gate_parallelism_data.get("max_workers", 1),
            key="gate_parallelism.max_workers",
        ),
        timeout_seconds=(
            _positive_int(
                raw_gate_plan_timeout,
                key="gate_parallelism.timeout_seconds",
            )
            if raw_gate_plan_timeout is not None
            else None
        ),
    )

    deploy_data = _as_mapping(data, "deploy")
    reuse_value = _as_mapping(deploy_data, "reuse", label="deploy.reuse")
    on_mismatch = str(reuse_value.get("on_mismatch", "rerun")).strip()
    if on_mismatch not in {"rerun", "fail"}:
        raise ConfigError("deploy.reuse.on_mismatch must be 'rerun' or 'fail'")
    fingerprints = _as_gate_list(
        reuse_value.get("fingerprints", []), key="deploy.reuse.fingerprints"
    )
    if any(item.always_rerun_on_deploy for item in fingerprints):
        raise ConfigError("deploy.reuse.fingerprints do not support always_rerun_on_deploy")
    deploy = DeployConfig(
        verify=_as_gate_list(deploy_data.get("verify", []), key="deploy.verify"),
        reuse=ReuseConfig(
            enabled=_boolean(reuse_value.get("enabled", False), key="deploy.reuse.enabled"),
            max_age_minutes=_positive_int(
                reuse_value.get("max_age_minutes", 60),
                key="deploy.reuse.max_age_minutes",
            ),
            on_mismatch=on_mismatch,
            fingerprints=fingerprints,
        ),
    )
    if queue.lookahead and (processing != "ordered" or not deploy.reuse.enabled):
        raise ConfigError("queue.lookahead requires ordered processing and deploy.reuse.enabled")
    gates = _as_gate_list(
        data.get("gates", []),
        key="gates",
        allow_paths=True,
        allow_parallel=True,
    )
    if any(g.cache_inputs for g in gates) and not (queue.lookahead and fingerprints):
        raise ConfigError("cache_inputs requires queue.lookahead and deploy.reuse.fingerprints")
    gate_names = [gate.name for gate in (*gates, *deploy.verify, *deploy.reuse.fingerprints)]
    if len(set(gate_names)) != len(gate_names):
        raise ConfigError("gate, deploy.verify, and deploy.reuse.fingerprint names must be unique")
    configured_names: set[str] = set()
    closed_groups: set[str] = set()
    current_group = ""
    for index, gate in enumerate(gates):
        if gate.parallel_group != current_group:
            if current_group:
                closed_groups.add(current_group)
            current_group = gate.parallel_group
            if current_group and current_group in closed_groups:
                raise ConfigError(
                    f"gates[{index}].parallel_group {current_group!r} must be contiguous"
                )
        for dependency in gate.needs:
            if dependency != "diff-check" and dependency not in configured_names:
                raise ConfigError(
                    f"gates[{index}].needs references {dependency!r}, which must be "
                    "the built-in diff-check or an earlier configured gate"
                )
        if gate_parallelism.total_workers and gate.workers > gate_parallelism.total_workers:
            raise ConfigError(f"gates[{index}].workers exceeds gate_parallelism.total_workers")
        if gate_parallelism.memory_mb and not 0 < gate.memory_mb <= gate_parallelism.memory_mb:
            raise ConfigError(f"gates[{index}].memory_mb must fit gate_parallelism.memory_mb")
        if gate.memory_mb and not gate_parallelism.memory_mb:
            raise ConfigError(f"gates[{index}].memory_mb requires gate_parallelism.memory_mb")
        if gate.workers > gate_parallelism.max_workers:
            raise ConfigError(f"gates[{index}].workers exceeds gate_parallelism.max_workers")
        configured_names.add(gate.name)

    return MergetrainConfig(
        project=ProjectConfig(name=project_name),
        state=state,
        git=git,
        queue=queue,
        notify=notify,
        gates=gates,
        path_policies=_path_policies(data.get("path_policies", [])),
        gate_parallelism=gate_parallelism,
        deploy=deploy,
        repo=repo_path,
        config_path=path,
        config_exists=exists,
        config_version=config_version,
    )


def _read_config_version(data: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """Return ``(config_version, migrated_data)``.

    An absent ``version:`` key means version 1 — every config written before
    versioning existed rides forward unchanged. A newer version is *recorded*,
    not rejected here: refusal is command-scoped (the deploy path fails closed;
    recovery stays permissive), so load_config never blocks. Older versions are
    migrated forward in memory only because re-serializing hand-edited YAML
    would lose comments and unknown keys.
    """

    raw = data.get("version", 1)
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ConfigError(f"config 'version' must be an integer, got {raw!r}")
    if raw < 1:
        raise ConfigError(f"config 'version' must be >= 1, got {raw}")
    data = {key: value for key, value in data.items() if key != "version"}
    if raw < CONFIG_VERSION:
        data = _migrate_config(data, from_version=raw)
    elif raw == CONFIG_VERSION:
        removed = sorted({"agent", "terminology"}.intersection(data))
        if removed:
            raise ConfigError("config version 2 removed top-level key(s): " + ", ".join(removed))
    return raw, data


def _migrate_config(data: dict[str, Any], *, from_version: int) -> dict[str, Any]:
    """Forward-migrate parsed config data without rewriting hand-edited YAML."""

    migrated = dict(data)
    if from_version < 2:
        migrated.pop("agent", None)
        migrated.pop("terminology", None)
    return migrated
