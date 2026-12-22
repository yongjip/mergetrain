import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from mergetrain.cli import main
from mergetrain.config import load_config
from mergetrain.errors import ConfigError
from mergetrain.persistence.connection import connect
from mergetrain.persistence.jobs import list_jobs

POLICIES = """version: 2
path_policies:
  - branches: ["**"]
    deny: ["shared/generated/**"]
  - branches: ["client/**", "ui/**"]
    allow: ["client/**", "shared/**"]
    deny: ["client/private/**"]
  - branches: ["client/login"]
    allow: ["client/**", "shared/**", "server/**"]
"""


class PathPolicies(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.repo = root / "control"
        self.task = root / "task"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.config = self.repo / ".mergetrain.yaml"
        self.config.write_text(POLICIES, encoding="utf-8")
        (self.repo / "outside.txt").write_text("outside")
        (self.repo / "client").mkdir()
        (self.repo / "client/old").write_text("inside")
        self.commit(self.repo)
        self.git("worktree", "add", "-qb", "client/login", str(self.task))
        (self.repo / "unrelated").touch()
        self.commit(self.repo)
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.db = load_config(repo=self.repo).state.db

    def git(self, *args, cwd=None):
        subprocess.run(["git", *args], cwd=cwd or self.repo, check=True)

    def commit(self, cwd):
        self.git("add", ".", cwd=cwd)
        self.git("commit", "-qm", "change", cwd=cwd)

    def cli(self, *args, success=False):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(["--repo", str(self.task), *args, "--json"])
        self.assertEqual(code == 0, success, out.getvalue())
        return json.loads(out.getvalue())

    def enqueue(self, branch="client/login", **kwargs):
        return self.cli("enqueue", "--task", "test", "--branch", branch, **kwargs)

    def test_behind_base_and_retry_and_supersede(self):
        (self.task / "shared").mkdir()
        (self.task / "shared/file").touch()
        self.commit(self.task)
        job = self.enqueue(success=True)["job"]
        conn = connect(self.db)
        self.addCleanup(conn.close)
        conn.execute("UPDATE deploy_queue SET status='blocked'")
        conn.commit()
        (self.task / "server").mkdir()
        (self.task / "server/file").touch()
        self.commit(self.task)
        for args in [
            ("retry", str(job["id"])),
            (
                "supersede",
                "--train-id",
                "old",
                "--replacement",
                "new",
                "client/login",
                str(self.task),
            ),
        ]:
            self.assertIn("server/file", str(self.cli(*args)))
            self.assertEqual([(j.id, j.status) for j in list_jobs(conn)], [(job["id"], "blocked")])

    def test_both_rename_endpoints_and_deny_override_using_control_config(self):
        (self.task / "outside.txt").rename(self.task / "client/new")
        (self.task / "client/old").rename(self.task / "outside new.txt")
        (self.task / ".mergetrain.yaml").write_text("version: 2\n")
        for subdir in ("shared/generated", "client/private"):
            (self.task / subdir).mkdir(parents=True)
            (self.task / subdir / "file").touch()
        self.commit(self.task)
        result = str(self.enqueue())
        for name in (
            "outside.txt",
            "outside new.txt",
            "shared/generated/file",
            "client/private/file",
        ):
            self.assertIn(name, result)
        self.assertNotIn("client/new", result)
        self.assertFalse(self.db.exists())

    def test_deny_only_checks_net_change(self):
        self.config.write_text('path_policies: [{branches: ["**"], deny: ["outside.txt"]}]')
        config = load_config(repo=self.task)
        self.assertEqual(
            config.to_dict()["path_policies"], [{"branches": ["**"], "deny": ["outside.txt"]}]
        )
        (self.task / "outside.txt").unlink()
        self.commit(self.task)
        self.assertIn("outside.txt", str(self.enqueue()))
        (self.task / "outside.txt").write_text("outside")
        (self.task / "README.md").touch()
        self.commit(self.task)
        self.enqueue(success=True)

    def test_hidden_untracked_file_blocks_enqueue_and_names_the_file(self):
        self.git("config", "status.showUntrackedFiles", "no")
        (self.task / "pending.py").touch()
        self.assertIn("pending.py", str(self.enqueue()))
        self.assertFalse(self.db.exists())

    def test_unmatched_branch(self):
        self.config.write_text('path_policies: [{branches: ["other/**"], deny: ["**"]}]')
        (self.task / "outside.txt").unlink()
        self.commit(self.task)
        self.enqueue(success=True)

    def test_no_common_ancestor(self):
        self.git("checkout", "--orphan", "ui/new", cwd=self.task)
        (self.task / "unrelated-root").touch()
        self.commit(self.task)
        self.assertIn("cannot determine changed paths", str(self.enqueue("ui/new")))
        self.assertFalse(self.db.exists())

    def test_bad_config(self):
        for rule in (
            "null",
            "{}",
            "[42]",
            "[{branches: ['**']}]",
            "[{allow: ['**']}]",
            "[{branches: ['**'], deny: []}]",
            "[{branches: ['**'], allow: ['../x']}]",
            "[{branches: ['**'], allow: ['**'], deni: ['secret']}]",
        ):
            with self.subTest(rule=rule), self.assertRaisesRegex(ConfigError, "path_policies"):
                self.config.write_text(f"path_policies: {rule}")
                load_config(repo=self.repo)
