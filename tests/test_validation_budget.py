from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from test_git_runner import make_demo_repo

from mergetrain.budget import GateBudget
from mergetrain.config import GateConfig, GateParallelismConfig, load_config
from mergetrain.deploy_plan import deploy_execution_policy_sha
from mergetrain.errors import CancellationRequested, ConfigError
from mergetrain.models import RunEvent
from mergetrain.observability import _gate_summary, active_estimate


class BudgetTests(TestCase):
    def test_shared_limits_and_cancellation(self):
        budget = GateBudget()
        gate = GateConfig("heavy", "unused", workers=2, memory_mb=400)
        for limits in (
            GateParallelismConfig(total_workers=3),
            GateParallelismConfig(memory_mb=700),
        ):
            cancel, waiting = Event(), Event()

            def attempt(waiting=waiting, limits=limits, cancel=cancel):
                waiting.set()
                with budget.admit(gate, limits, cancel):
                    return True

            with ThreadPoolExecutor(1) as pool:
                with budget.admit(gate, limits, cancel):
                    other = pool.submit(attempt)
                    self.assertTrue(waiting.wait(2))
                    self.assertFalse(other.done())
                    cancel.set()
                    with self.assertRaises(CancellationRequested):
                        other.result(timeout=2)
                cancel.clear()
                self.assertTrue(attempt())
                self.assertEqual((budget.workers, budget.memory_mb), (0, 0))

    def test_config_rejects_unbounded_cost_and_binds_approval(self):
        with TemporaryDirectory() as tmp:
            repo, _ = make_demo_repo(Path(tmp), reuse_enabled=True)
            path = repo / ".mergetrain.yaml"
            text = path.read_text().replace(
                "queue:\n", "queue:\n  processing: ordered\n  lookahead: true\n"
            )
            path.write_text(text)
            default = deploy_execution_policy_sha(load_config(repo=repo))
            config = (
                text.replace("queue:\n", "queue:\n  validation_slots: 3\n").replace(
                    "  - name: marker", "  - name: marker\n    memory_mb: 512"
                )
                + "\ngate_parallelism:\n  total_workers: 2\n  memory_mb: 1024\n"
            )
            path.write_text(config)
            parsed = load_config(repo=repo)
            self.assertEqual(parsed.queue.validation_slots, 3)
            self.assertNotEqual(default, deploy_execution_policy_sha(parsed))
            for key, value in (
                ("slots: 3", "slots: 9"),
                ("512", "2048"),
                ("    memory_mb: 512", ""),
                ("total_workers: 2", "total_workers: 0"),
            ):
                path.write_text(config.replace(key, value))
                with self.assertRaises(ConfigError):
                    load_config(repo=repo)

    def test_estimate_requires_successes_of_same_mode_and_never_reports_false_zero(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        events = []

        def add(token, phase, state, offset, detail=""):
            events.append(
                RunEvent(
                    len(events) + 1,
                    phase,
                    state,
                    "",
                    (start + timedelta(seconds=offset)).isoformat(),
                    claim_token=token,
                    detail=detail,
                )
            )

        add("deploy", "claiming", "active", 0, "mode=deploy")
        add("deploy", "complete", "success", 1)
        add("bad", "claiming", "active", 2)
        add("bad", "failed", "error", 3)
        for i, seconds in enumerate([12, 30, 18]):
            add(str(i), "claiming", "active", 100 * i)
            add(str(i), "ready", "success", 100 * i + seconds)
        add("active", "claiming", "active", 300)
        self.assertIsNone(active_estimate(events[:8] + events[-1:], "active"))
        add("active", "gating", "active", 301)
        from dataclasses import replace

        events[-1] = replace(events[-1], message="Running gate 2/3: tests")
        with patch(
            "mergetrain.observability.utc_now",
            return_value=(start + timedelta(seconds=305)).isoformat(),
        ):
            estimate = active_estimate(events, "active")
            self.assertEqual(estimate["remaining_seconds"], 13)
            self.assertEqual(estimate["estimated_finish_at"], "2026-01-01T00:05:18Z")
            self.assertEqual(
                estimate["longest_active_gate"], {"name": "tests", "elapsed_seconds": 4}
            )
        with patch(
            "mergetrain.observability.utc_now",
            return_value=(start + timedelta(seconds=325)).isoformat(),
        ):
            self.assertIsNone(active_estimate(events, "active")["remaining_seconds"])
        rows = [
            {"name": "test", "state": s, "duration_seconds": None}
            for s in ("success", "reused", "skipped")
        ]
        self.assertEqual(_gate_summary(rows)[0]["reuse_rate"], 0.5)
