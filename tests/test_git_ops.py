from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from mergetrain.config import load_config
from mergetrain.git_ops import _parse_worktree_porcelain, git_changed_paths, git_worktree_status


class DirtyPathTests(unittest.TestCase):
    def test_the_first_dirty_path_keeps_its_first_character(self) -> None:
        # Stripping the whole porcelain output took the first line's leading
        # status space, so enqueue reported "pp.py" for a modified app.py.
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            names = ("a.txt", "app.py", "lib.py")
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
            subprocess.run(
                ["git", "config", "user.email", "test@example.invalid"], cwd=repo, check=True
            )
            for name in names:
                (repo / name).write_text("one\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-qm", "seed"], cwd=repo, check=True)
            for name in names:
                (repo / name).write_text("two\n", encoding="utf-8")

            status = git_worktree_status(repo)
            self.assertFalse(status.clean)
            self.assertEqual(status.dirty_paths, names)


    @unittest.skipUnless(os.name == "posix", "Windows rejects control characters in paths")
    def test_fork_and_train_comparisons_preserve_literal_filenames(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)

            def git(*args):
                subprocess.run(["git", *args], cwd=repo, check=True)

            git("init", "-q", "-b", "main")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.invalid")
            git("commit", "-qm", "base", "--allow-empty")
            git("branch", "topic")
            (repo / "main-only").touch()
            git("add", ".")
            git("commit", "-qm", "main change")
            git("checkout", "-q", "topic")
            name = "part\r\npart.txt"
            (repo / name).touch()
            git("add", ".")
            git("commit", "-qm", "topic change")
            config = load_config(repo=repo)
            self.assertEqual(
                git_changed_paths(config, repo, "main", "topic", merge_base=True), (name,)
            )
            self.assertCountEqual(
                git_changed_paths(config, repo, "main", "topic"), ("main-only", name)
            )


class WorktreePorcelainTests(unittest.TestCase):
    def test_path_cannot_forge_a_branch_attribute(self) -> None:
        output = (
            "worktree /tmp/decoy\nbranch refs/heads/agent/target\0"
            "HEAD abc\0branch refs/heads/agent/decoy\0\0"
        )

        self.assertEqual(_parse_worktree_porcelain(output, "agent/target"), ())

    def test_path_whitespace_is_preserved(self) -> None:
        output = (
            "worktree /tmp/path with a trailing space \0"
            "HEAD abc\0branch refs/heads/agent/target\0\0"
        )

        self.assertEqual(
            _parse_worktree_porcelain(output, "agent/target"),
            (Path("/tmp/path with a trailing space "),),
        )

    def test_prunable_registration_is_not_live(self) -> None:
        output = (
            "worktree /tmp/gone\0HEAD abc\0branch refs/heads/agent/target\0"
            "prunable gitdir file points to non-existent location\0\0"
        )

        self.assertEqual(_parse_worktree_porcelain(output, "agent/target"), ())

    def test_multiple_live_matches_are_preserved_for_fail_closed_resolution(self) -> None:
        output = (
            "worktree /tmp/one\0HEAD abc\0branch refs/heads/agent/target\0\0"
            "worktree /tmp/two\0HEAD def\0branch refs/heads/agent/target\0\0"
        )

        self.assertEqual(
            _parse_worktree_porcelain(output, "agent/target"),
            (Path("/tmp/one"), Path("/tmp/two")),
        )


if __name__ == "__main__":
    unittest.main()
