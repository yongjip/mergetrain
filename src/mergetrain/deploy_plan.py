"""Stable identities for deploy destinations and human-reviewed plans."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .config import MergetrainConfig
from .git_destination import ResolvedGitDestination, resolve_git_destination
from .models import Job
from .reuse import _sha256_json, gate_policy_sha, train_identity_sha


def deploy_destination_sha(config: MergetrainConfig) -> str:
    """Hash the exact Git destination without persisting remote credentials."""

    return resolve_git_destination(config).destination_sha


def _execution_policy_identity(config: MergetrainConfig) -> dict[str, Any]:
    """Return the configured QA/deploy policy that an approval authorizes."""

    identity: dict[str, Any] = {
        "version": 1,
        "gate_policy_sha": gate_policy_sha(config),
        "reuse": {
            # A frozen hash input. It recorded a per-call authorization flag
            # that no longer exists; changing it would invalidate stored
            # --auto approvals and confirmed plan hashes.
            "authorized": False,
            "configured": config.deploy.reuse.enabled,
            "max_age_minutes": config.deploy.reuse.max_age_minutes,
            "on_mismatch": config.deploy.reuse.on_mismatch,
        },
        "verify": [
            {
                "name": hook.name,
                "run": hook.run,
                "always_rerun_on_deploy": hook.always_rerun_on_deploy,
            }
            for hook in config.deploy.verify
        ],
    }
    # Keep the published batch identity byte-for-byte stable, including
    # existing --auto approvals. Selecting ordered processing is a policy
    # change and cannot inherit a batch approval or confirmed deploy plan.
    if config.queue.processing != "batch":
        identity["processing"] = config.queue.processing
        # Earlier unreleased ordered approvals also required post-push verify
        # to finish before the next landing. Do not silently relax that policy.
        identity["processing_version"] = 2
    if config.queue.lookahead:
        identity["lookahead"] = True
        if config.queue.validation_slots != 2:
            identity["validation_slots"] = config.queue.validation_slots
    return identity


def deploy_execution_policy_sha(config: MergetrainConfig) -> str:
    """Hash the configured gates, reuse policy, and verify hooks."""

    return _sha256_json(_execution_policy_identity(config))


def verification_policy_sha(config: MergetrainConfig) -> str:
    """Hash the configured behavior that a later verification re-run repeats."""

    return _sha256_json(
        {
            "version": 1,
            "project": config.project.name,
            "integration_ref": config.git.integration_ref,
            "command_timeout_seconds": config.queue.command_timeout_seconds,
            "verify": [
                {
                    "name": hook.name,
                    "run": hook.run,
                }
                for hook in config.deploy.verify
            ],
        }
    )


def deploy_plan_sha(
    config: MergetrainConfig,
    jobs: Iterable[Job],
    *,
    destination: ResolvedGitDestination | None = None,
) -> str:
    """Hash the exact train, destination, and policy shown for approval."""

    ordered = list(jobs)
    return _sha256_json(
        {
            "version": 2,
            "train_identity_sha": train_identity_sha(ordered),
            "destination_sha": (
                destination or resolve_git_destination(config)
            ).destination_sha,
            "execution_policy": _execution_policy_identity(config),
        }
    )
