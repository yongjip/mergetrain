"""Real local Git remote and a barrier that a serial runner cannot pass."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from test_git_runner import SHELL_PYTHON, git, make_demo_repo

from mergetrain.config import load_config
from mergetrain.daemon import daemon_tick
from mergetrain.deploy_plan import deploy_destination_sha, deploy_execution_policy_sha
from mergetrain.errors import ConfigError
from mergetrain.git_runner import GitRunner
from mergetrain.lookahead import Lookahead
from mergetrain.persistence.connection import connect
from mergetrain.persistence.jobs import enqueue_job, get_job


class _LookaheadFixture(unittest.TestCase):
    extra_queue = ""
    extra_config = ""
    extra_gate = ""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)
        (root / "check.py").write_text("""
import os, subprocess, sys, time
from pathlib import Path
root = Path(__file__).parent
def rev(ref):
    return subprocess.check_output(['git', 'rev-parse', ref], text=True).strip()
assert Path('a.txt').exists()
if Path('b.txt').exists():
    assert rev('HEAD^1') == rev(sys.argv[1]) == rev(os.environ['MERGETRAIN_INTEGRATION_REF'])
    if Path('c.txt').exists():
        (root / 'third').touch()
        sys.exit(0)
    with (root / 'second').open('a') as f:
        f.write(rev('HEAD') + '\\n')
    if (root / 'wait-for-third').exists():
        for _ in range(200):
            if (root / 'third').exists():
                break
            time.sleep(.05)
        assert (root / 'third').exists()
    assert not (root / 'break-second').exists()
else:
    for _ in range(200):
        if (root / 'second').exists():
            break
        time.sleep(.05)
    assert (root / 'second').exists(), 'second did not overlap first'
    assert not (root / 'break-first').exists()
""")
        self.repo, _ = make_demo_repo(
            root,
            reuse_enabled=True,
            gate_command=f'{SHELL_PYTHON} "{root / "check.py"}" ${{integration_ref}}',
        )
        self.path = self.repo / ".mergetrain.yaml"
        self.path.write_text(
            self.path.read_text()
            .replace(
                "queue:\n", f"queue:\n  processing: ordered\n  lookahead: true\n{self.extra_queue}"
            )
            .replace("  - name: marker\n", "  - name: marker\n" + self.extra_gate)
            + self.extra_config
        )
        self.config = load_config(repo=self.repo)
        self.conn = connect(self.config.state.db)
        self.addCleanup(self.conn.close)
        self.ahead = Lookahead()
        self.addCleanup(self.ahead.close)
        self.owner = f"test:{os.getpid()}"
        self.remote = root / "remote.git"
        self.base = git(self.remote, "rev-parse", "main")
        branch = root / "b"
        git(self.repo, "worktree", "add", "-b", "feature/b", str(branch), "main")
        (branch / "b.txt").write_text("b\n")
        git(branch, "add", "b.txt")
        git(branch, "commit", "-m", "b")
        self.ids = []
        for name in ["feature/a", "feature/b"]:
            job = enqueue_job(
                self.conn,
                task=name,
                branch=name,
                auto_deploy=True,
                base_sha=self.base,
                head_sha=git(self.repo, "rev-parse", name),
                approval_destination_sha=deploy_destination_sha(self.config),
                approval_execution_policy_sha=deploy_execution_policy_sha(self.config),
            )
            self.ids.append(job.id)

    def tick(self):
        config = self.config
        return daemon_tick(
            db_path=str(config.state.db),
            owner=self.owner,
            processing=config.queue.processing,
            say=lambda _: None,
            approval_destination_sha=deploy_destination_sha(config),
            approval_execution_policy_sha=deploy_execution_policy_sha(config),
            process_batch=lambda conn, jobs: GitRunner(config, lookahead=self.ahead).process_batch(
                conn, jobs, deploy=True, keep_worktree=False, owner=self.owner
            ),
        )

    def enqueue_third(self):
        branch = self.root / "c"
        git(self.repo, "worktree", "add", "-b", "feature/c", str(branch), "main")
        (branch / "c.txt").write_text("c")
        git(branch, "add", "c.txt")
        git(branch, "commit", "-m", "c")
        return enqueue_job(
            self.conn,
            task="third",
            branch="feature/c",
            auto_deploy=True,
            base_sha=self.base,
            head_sha=git(branch, "rev-parse", "HEAD"),
            approval_destination_sha=deploy_destination_sha(self.config),
            approval_execution_policy_sha=deploy_execution_policy_sha(self.config),
        )


class SharedLimitTests(_LookaheadFixture):
    extra_config = "\ngate_parallelism:\n  memory_mb: 700\n"
    extra_gate = "    memory_mb: 400\n"

    def test_memory_admission_covers_head_and_successor(self):
        (self.root / "check.py").write_text("""
from pathlib import Path
import time
root = Path(__file__).parent
lock = root / "active"
lock.mkdir()
try:
    time.sleep(0.5)
    (root / ("b.done" if Path("b.txt").exists() else "a.done")).touch()
finally:
    lock.rmdir()
""")
        self.assertEqual(self.config.gates[0].memory_mb, 400)
        self.assertEqual(self.tick(), "landed:1")
        self.assertEqual(self.tick(), "landed:1")
        self.assertTrue((self.root / "a.done").exists())
        self.assertTrue((self.root / "b.done").exists())
        job = get_job(self.conn, self.ids[1])
        self.assertEqual(job.reused_validation_sha, job.deploy_sha)


class ThreeSlotTests(_LookaheadFixture):
    extra_queue = "  validation_slots: 3\n"

    def test_three_checks_overlap_and_only_the_current_job_can_land(self):
        check = self.root / "check.py"
        check.write_text(
            check.read_text().replace("(root / 'second').exists()", "(root / 'third').exists()")
        )
        (self.root / "wait-for-third").touch()
        third = self.enqueue_third()
        for job_id in [*self.ids, third.id]:
            self.assertEqual(self.tick(), "landed:1")
            self.assertTrue((self.root / "third").exists())
            job = get_job(self.conn, job_id)
            self.assertEqual(job.status, "deployed")
            self.assertEqual(git(self.remote, "rev-parse", "main"), job.deploy_sha)
            if job_id != self.ids[0]:
                self.assertEqual(job.reused_validation_sha, job.deploy_sha)
        self.assertEqual(len((self.root / "second").read_text().splitlines()), 1)


class LookaheadTests(_LookaheadFixture):
    def test_continuous_daemon_uses_the_same_worker_across_ticks(self):
        package = Path(__file__).resolve().parents[1] / "src"
        daemon = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "mergetrain",
                "--repo",
                str(self.repo),
                "daemon",
                "--interval",
                "1",
            ],
            cwd=self.root,
            env={**os.environ, "PYTHONPATH": str(package)},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            until = time.monotonic() + 30
            while time.monotonic() < until and daemon.poll() is None:
                if get_job(self.conn, self.ids[1]).status == "deployed":
                    break
                time.sleep(0.1)
        finally:
            daemon.terminate()
            output, _ = daemon.communicate(timeout=15)
        self.assertEqual(
            get_job(self.conn, self.ids[1]).reused_validation_sha,
            git(self.remote, "rev-parse", "main"),
            output,
        )
        self.assertEqual(len((self.root / "second").read_text().splitlines()), 1)

    def test_manual_or_differently_approved_successor_is_never_started(self):
        from dataclasses import replace
        from io import StringIO

        first, second = [get_job(self.conn, i) for i in self.ids]
        for change in (
            {"auto_deploy": False},
            {"approval_destination_sha": "other"},
            {"approval_execution_policy_sha": "other"},
            {"head_sha": ""},
            {"status": "blocked"},
            {"cancel_requested_at": "now"},
        ):
            self.ahead.schedule(
                self.config, first, [replace(second, **change)], self.base, StringIO()
            )
            self.assertFalse(self.ahead.slots)

    def test_overlap_and_exact_reuse_in_order(self):
        self.assertEqual(self.tick(), "landed:1")
        first = git(self.remote, "rev-parse", "main")
        self.assertEqual(first, git(self.repo, "rev-parse", "feature/a"))
        self.assertEqual(get_job(self.conn, self.ids[1]).status, "queued")
        self.assertEqual(self.tick(), "landed:1")
        second = git(self.remote, "rev-parse", "main")
        self.assertEqual(git(self.remote, "rev-parse", "main^1"), first)
        self.assertEqual((self.root / "second").read_text().splitlines(), [second])
        self.assertEqual(get_job(self.conn, self.ids[1]).reused_validation_sha, second)

    def test_next_pair_overlaps_while_second_is_still_running(self):
        (self.root / "wait-for-third").touch()
        self.assertEqual(self.tick(), "landed:1")
        third = self.enqueue_third()
        self.assertEqual(self.tick(), "landed:1")
        self.assertTrue((self.root / "third").exists())
        self.assertEqual(self.tick(), "landed:1")
        self.assertEqual(
            get_job(self.conn, third.id).reused_validation_sha,
            git(self.remote, "rev-parse", "main"),
        )

    def test_moved_branch_is_blocked_even_if_lookahead_passed(self):
        self.assertEqual(self.tick(), "landed:1")
        git(self.root / "b", "commit", "--allow-empty", "-m", "unapproved edit")
        self.assertEqual(self.tick(), "no_landing:1")
        self.assertEqual(get_job(self.conn, self.ids[1]).status, "blocked")

    def test_failed_head_cannot_be_passed(self):
        (self.root / "break-first").touch()
        self.assertEqual(self.tick(), "no_landing:1")
        self.assertEqual(self.tick(), "idle")
        self.assertEqual(git(self.remote, "rev-parse", "main"), self.base)

    def test_failed_candidate_never_reused(self):
        (self.root / "break-second").touch()
        self.assertEqual(self.tick(), "landed:1")
        self.assertEqual(self.tick(), "no_landing:1")
        self.assertEqual(get_job(self.conn, self.ids[1]).status, "failed")

    def test_changed_base_invalidates_result(self):
        self.assertEqual(self.tick(), "landed:1")
        git(self.repo, "merge", "--ff-only", "feature/a")
        git(self.repo, "commit", "--allow-empty", "-m", "outside change")
        git(self.repo, "push", "origin", "main")
        self.assertEqual(self.tick(), "landed:1")
        self.assertFalse(get_job(self.conn, self.ids[1]).reused_validation_sha)
        self.assertEqual(len((self.root / "second").read_text().splitlines()), 2)

    def test_policy_binding_and_constraints(self):
        content = self.path.read_text()
        self.path.write_text(content.replace("lookahead: true", "lookahead: false"))
        self.assertNotEqual(
            deploy_execution_policy_sha(self.config),
            deploy_execution_policy_sha(load_config(repo=self.repo)),
        )
        for invalid in [
            content.replace("ordered", "batch"),
            content.replace("enabled: true", "enabled: false"),
        ]:
            self.path.write_text(invalid)
            with self.assertRaises(ConfigError):
                load_config(repo=self.repo)
