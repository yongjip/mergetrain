"""Keep routine CI small and require exact-commit evidence for publication."""

import os
import subprocess
import unittest
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github/workflows"


def workflow(name):
    return yaml.load((WORKFLOWS / name).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


class CIMatrixTests(unittest.TestCase):
    def test_four_routine_combinations(self):
        ci = workflow("ci.yml")
        self.assertEqual(set(ci["on"]), {"push", "pull_request"})
        matrix = ci["jobs"]["test"]["strategy"]["matrix"]
        self.assertEqual(set(matrix), {"include"})
        self.assertCountEqual(
            [(entry["os"], entry["python-version"]) for entry in matrix["include"]],
            [
                ("ubuntu-latest", "3.10"),
                ("ubuntu-latest", "3.15"),
                ("macos-15-intel", "3.12"),
                ("windows-latest", "3.13"),
            ],
        )

    def test_sdist_test_execution_is_reserved_for_release(self):
        for workflow_name, job, options in (
            ("ci.yml", "package", "--collect-only "),
            ("release-checks.yml", "sdist", ""),
            ("release.yml", "build", ""),
        ):
            with self.subTest(workflow=workflow_name):
                steps = workflow(workflow_name)["jobs"][job]["steps"]
                commands = [step.get("run", "") for step in steps]
                self.assertIn(
                    f"bash scripts/check_sdist.sh {options}dist/*.tar.gz",
                    "\n".join(commands),
                )

    def test_release_checks_expand_only_the_matrix(self):
        release = workflow("release-checks.yml")
        self.assertEqual(set(release["on"]), {"workflow_dispatch"})
        job = release["jobs"]["test"]
        matrix = job["strategy"]["matrix"]
        self.assertEqual(set(matrix), {"os", "python-version", "include"})
        self.assertCountEqual(matrix["os"], ["ubuntu-latest", "macos-15-intel"])
        self.assertCountEqual(matrix["python-version"], [f"3.{n}" for n in range(10, 16)])
        self.assertEqual(matrix["include"], [{"os": "windows-latest", "python-version": "3.13"}])
        self.assertEqual(job["steps"], workflow("ci.yml")["jobs"]["test"]["steps"])
        self.assertEqual(job["runs-on"], "${{ matrix.os }}")
        self.assertNotIn("continue-on-error", job)

    @unittest.skipUnless(os.name == "posix", "production verifier runs on Ubuntu")
    def test_publication_requires_a_successful_run_on_the_authenticated_commit(self):
        jobs = workflow("release.yml")["jobs"]
        self.assertEqual(jobs["build"]["needs"], "verify")
        steps = jobs["verify"]["steps"]
        step = next(s for s in steps if "release-checks.yml" in s.get("run", ""))
        self.assertEqual(
            step["env"]["RELEASE_COMMIT_SHA"], "${{ steps.source.outputs.commit_sha }}"
        )
        fake = """
gh() {
  [ "$*" = "run list --repo owner/repo --workflow release-checks.yml --branch main --event workflow_dispatch --commit abc123 --limit 1 --json conclusion --jq .[0].conclusion" ] || return 2
  echo "$VERDICT"
}
"""
        for verdict in ("success", "", "failure", "cancelled", "null"):
            with self.subTest(verdict=verdict):
                result = subprocess.run(
                    ["bash", "-ec", fake + step["run"]],
                    env={
                        **os.environ,
                        "GITHUB_REPOSITORY": "owner/repo",
                        "RELEASE_COMMIT_SHA": "abc123",
                        "VERDICT": verdict,
                    },
                    capture_output=True,
                )
                self.assertEqual(result.returncode == 0, verdict == "success")
