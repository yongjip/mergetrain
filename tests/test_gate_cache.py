"""Exercise gate reuse through real local Git, including stacked auto jobs."""

from __future__ import annotations

import os
import threading
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from test_git_runner import SHELL_PYTHON, git, make_demo_repo, py_path

from mergetrain.candidate import validate_candidate
from mergetrain.config import load_config
from mergetrain.daemon import daemon_tick
from mergetrain.deploy_plan import deploy_destination_sha, deploy_execution_policy_sha
from mergetrain.errors import CancellationRequested, CommandFailed, ConfigError
from mergetrain.gate_cache import GateCache
from mergetrain.gate_runner import GateRunner
from mergetrain.git_runner import GitRunner
from mergetrain.lookahead import Lookahead
from mergetrain.persistence.connection import connect
from mergetrain.persistence.jobs import enqueue_job, get_job
from mergetrain.persistence.transactions import utc_now


class GateCacheTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = self.root / "tool"
        self.env.write_text("v1")
        self.repo, self.marker = make_demo_repo(
            self.root,
            reuse_enabled=True,
            fingerprint_command=f'''{SHELL_PYTHON} -c "print(open('{py_path(self.env)}').read())"''',
        )
        self.path = self.repo / ".mergetrain.yaml"
        self.text = (
            self.path.read_text()
            .replace("queue:\n", "queue:\n  processing: ordered\n  lookahead: true\n")
            .replace("  - name: marker", "  - name: marker\n    cache_inputs: [app.txt]")
        )
        self.path.write_text(self.text)
        self.config = load_config(repo=self.repo)
        self.policy = deploy_execution_policy_sha(self.config)
        self.cache = GateCache()
        self.tree = self.root / "test"
        git(self.repo, "worktree", "add", "--detach", str(self.tree), "feature/a")
        self.base = git(self.repo, "rev-parse", "main")

    def check(self):
        return validate_candidate(
            self.config,
            GateRunner(self.config),
            worktree=self.tree,
            base=self.base,
            head=git(self.tree, "rev-parse", "HEAD"),
            log=StringIO(),
            pulse=lambda: None,
            cache=self.cache,
            policy=self.policy,
            destination="dest",
        )

    def test_cache_invalidation(self):
        self.assertFalse(self.check())
        first = self.check()
        self.assertTrue(first)
        self.assertEqual(self.check(), first)
        self.env.write_text("v2")
        self.assertFalse(self.check())
        (self.tree / "app.txt").write_text("changed")
        git(self.tree, "commit", "-am", "change")
        self.assertFalse(self.check())
        self.policy = "different policy"
        self.assertFalse(self.check())
        git(self.tree, "rm", "app.txt")
        git(self.tree, "commit", "-m", "remove")
        self.assertFalse(self.check())
        self.assertFalse(self.check())
        self.assertEqual(self.marker.read_text(), "xxxxxx")

    def test_failed_plan_never_publishes_a_passed_gate(self):
        extra = f"""  - name: failing
    run: {SHELL_PYTHON} -c "raise SystemExit(1)"
"""
        self.path.write_text(self.text.replace("deploy:\n", extra + "deploy:\n"))
        self.config = load_config(repo=self.repo)
        self.policy = deploy_execution_policy_sha(self.config)
        for _ in range(2):
            with self.assertRaises(CommandFailed):
                self.check()
            self.assertFalse(self.cache.entries)
        self.assertEqual(self.marker.read_text(), "xx")

    def test_directory_key_tracks_nested_edits(self):
        self.path.write_text(self.text.replace("[app.txt]", "[src]"))
        self.config = load_config(repo=self.repo)
        self.policy = deploy_execution_policy_sha(self.config)
        folder = self.tree / "src" / "data"
        folder.mkdir(parents=True)
        for version in ("one", "two"):
            (folder / "input.txt").write_text(version)
            git(self.tree, "add", "src")
            git(self.tree, "commit", "-m", version)
            self.assertFalse(self.check())
            self.assertTrue(self.check())
        self.assertEqual(self.marker.read_text(), "xx")

    def test_invalid_config_and_approval_change(self):
        for bad in ("[]", "[../app]", "[app*]", "[app, app]", "[., app]", "true"):
            self.path.write_text(self.text.replace("[app.txt]", bad))
            with self.assertRaises(ConfigError):
                load_config(repo=self.repo)
        for text in (
            self.text.replace("lookahead: true", "lookahead: false"),
            self.text.replace("cache_inputs:", "always_rerun_on_deploy: true\n    cache_inputs:"),
        ):
            self.path.write_text(text)
            with self.assertRaises(ConfigError):
                load_config(repo=self.repo)
        self.path.write_text(self.text.replace("    cache_inputs: [app.txt]\n", ""))
        self.assertNotEqual(deploy_execution_policy_sha(load_config(repo=self.repo)), self.policy)

    def test_failed_canceled_and_expired_evidence(self):
        keys = {"gate": ("dest", "policy", "env", "gate", "input")}
        cancel = threading.Event()
        with self.assertRaises(ValueError):
            with self.cache.reserve(keys, 5) as owner:
                owner.completed["gate"] = utc_now()
                with self.cache.reserve(keys, 5) as follower:
                    cancel.set()
                    with self.assertRaises(CancellationRequested):
                        follower.lookup("gate", cancel)
                raise ValueError
        self.assertFalse(self.cache.entries)
        with self.cache.reserve(keys, 5) as owner:
            owner.completed["gate"] = "2000-01-01T00:00:00Z"
        with self.cache.reserve(keys, 5) as later:
            self.assertFalse(later.prior)
        self.assertFalse(self.cache.entries)

    def test_stacked_jobs_keep_both_landings_and_only_share_matching_gate(self):
        counter = self.root / "whole"
        extra = f"""  - name: whole
    cache_inputs: ['.']
    run: {SHELL_PYTHON} -c "open('{py_path(counter)}', 'a').write('x')"
"""
        self.path.write_text(self.text.replace("deploy:\n", extra + "deploy:\n"))
        config = load_config(repo=self.repo)
        conn = connect(config.state.db)
        self.addCleanup(conn.close)
        ahead = Lookahead()
        self.addCleanup(ahead.close)
        git(self.tree, "switch", "-c", "feature/b")
        (self.tree / "b.txt").write_text("b")
        git(self.tree, "add", "b.txt")
        git(self.tree, "commit", "-m", "stacked")
        destination = deploy_destination_sha(config)
        policy = deploy_execution_policy_sha(config)
        jobs = [
            enqueue_job(
                conn,
                task=name,
                branch=name,
                base_sha=self.base,
                head_sha=git(self.repo, "rev-parse", name),
                auto_deploy=True,
                approval_destination_sha=destination,
                approval_execution_policy_sha=policy,
            )
            for name in ("feature/a", "feature/b")
        ]
        owner = f"test:{os.getpid()}"
        for job in jobs:
            result = daemon_tick(
                db_path=str(config.state.db),
                owner=owner,
                processing="ordered",
                say=lambda _: None,
                approval_destination_sha=destination,
                approval_execution_policy_sha=policy,
                process_batch=lambda db, batch: GitRunner(config, lookahead=ahead).process_batch(
                    db, batch, deploy=True, keep_worktree=False, owner=owner
                ),
            )
            self.assertEqual(result, "landed:1")
            self.assertEqual(get_job(conn, job.id).status, "deployed")
            self.assertEqual(git(self.root / "remote.git", "rev-parse", "main"), job.head_sha)
        self.assertEqual(self.marker.read_text(), "x")
        self.assertEqual(counter.read_text(), "xx")
