import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@unittest.skipUnless(os.name == "posix", "project runner uses POSIX shell scripts")
class ProjectGates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(os.environ, PATH=str(self.root), MERGETRAIN_CI_WAIT_SECONDS="0")
        self.command("git", "echo test-commit")

    def command(self, name, script):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n" + script + "\n")
        path.chmod(0o755)

    def verify(self, expected):
        result = subprocess.run(
            ["/bin/bash", SCRIPTS / "verify-ci.sh"], env=self.env, capture_output=True
        )
        self.assertEqual(result.returncode, expected, result)

    def test_ci_unavailable(self):
        self.verify(75)
        self.command("gh", "exit 1")
        self.verify(75)
        self.env["PATH"] += os.pathsep + os.defpath
        self.command("gh", 'test "$1" = auth')
        self.verify(75)

    def test_ci_outcomes(self):
        self.env["PATH"] += os.pathsep + os.defpath
        self.command(
            "gh",
            """
case "$1 $2" in
  "auth token") exit 0 ;;
  "run list") echo "$RUN" ;;
  "run view") echo "$FAILURES" ;;
  *) exit 1 ;;
esac""",
        )
        for run, failures, expected in [
            ("", "0", 75),
            ("queued||url|42", "0", 75),
            ("in_progress||url|42", "0", 75),
            ("completed|cancelled|url|42", "0", 75),
            ("completed|failure|url|42", "0", 75),
            ("completed|failure|url|42", "1", 1),
            ("completed|success|url|42", "0", 0),
        ]:
            with self.subTest(run=run, failures=failures):
                self.env.update(RUN=run, FAILURES=failures)
                self.verify(expected)

    def test_gate_uses_control_environment_before_launcher_path(self):
        self.env["PATH"] += os.pathsep + os.defpath
        self.command("git", 'echo "$CONTROL/.git"')
        self.env["CONTROL"] = str(self.root / "control with spaces")
        self.command("python3.15", "exit 1")
        self.command("control with spaces/.venv/bin/python3.15", 'echo "$1"')
        self.command("control with spaces/.venv-3.15/bin/python3.15", 'echo "preferred $1"')
        out = subprocess.check_output(
            ["/bin/sh", SCRIPTS / "dev-gate.sh", "python3.15", "one argument"],
            env=self.env,
            text=True,
        )
        self.assertEqual(out.strip(), "preferred one argument")

    def test_fingerprint_tracks_git_packages_and_gate_settings(self):
        self.env["PATH"] += os.pathsep + os.environ["PATH"]
        self.env["PYTHONPATH"] = str(self.root)

        def fingerprint():
            return subprocess.check_output(
                [sys.executable, SCRIPTS / "toolchain_fingerprint.py"], env=self.env, text=True
            ).strip()

        initial = fingerprint()
        self.assertRegex(initial, r"^[0-9a-f]{64}$")
        self.assertEqual(initial, fingerprint())
        self.command("git", "echo other-version")
        self.assertNotEqual(initial, fingerprint())
        self.command("git", "echo test-commit")
        package = self.root / "demo-1.dist-info"
        package.mkdir()
        metadata = package / "METADATA"
        metadata.write_text("Name: demo\nVersion: 1\n")
        before = fingerprint()
        metadata.write_text("Name: demo\nVersion: 2\n")
        self.assertNotEqual(before, fingerprint())
        updated = fingerprint()
        self.env["PYTEST_ADDOPTS"] = "-x"
        self.assertNotEqual(fingerprint(), updated)
