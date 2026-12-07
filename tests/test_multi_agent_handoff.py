import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "multi-agent-handoff" / "scripts"))

import handoff_cli  # noqa: E402


class TestMultiAgentHandoff(unittest.TestCase):
    def test_validate_task_id_and_render_brief(self) -> None:
        self.assertEqual(handoff_cli.validate_task_id("auth-tests_01"), "auth-tests_01")
        for bad in ["A", "UpperCase", "../escape", "bad slug", "x"]:
            with self.assertRaises(ValueError):
                handoff_cli.validate_task_id(bad)

        brief = handoff_cli.render_brief(
            task_id="fix-api",
            goal="Handle empty payload gracefully",
            owned_files=["src/api.py", "tests/test_api.py"],
            verify_cmd="python -m unittest discover -s tests",
            forbidden_files=["pyproject.toml"],
        )
        self.assertIn("`src/api.py`", brief)
        self.assertIn("`pyproject.toml`", brief)
        self.assertIn("python -m unittest discover -s tests", brief)

    def test_worktree_prepare_review_scope_and_cleanup(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "sample-repo"
            repo.mkdir()
            (repo / "src").mkdir()
            (repo / "src" / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
            (repo / "config.toml").write_text("locked = true\n", encoding="utf-8")
            (repo / "test_app.py").write_text(
                "import unittest\nfrom src import app\n"
                "class T(unittest.TestCase):\n"
                "    def test_val(self): self.assertGreaterEqual(app.VALUE, 1)\n",
                encoding="utf-8",
            )

            for cmd in [
                ["git", "init", "-b", "main"],
                ["git", "config", "user.name", "Test Bot"],
                ["git", "config", "user.email", "test@example.com"],
                ["git", "add", "."],
                ["git", "commit", "-m", "init"],
            ]:
                subprocess.run(cmd, cwd=str(repo), check=True, capture_output=True)

            wt_root = tmp_path / "worktrees"
            prep = handoff_cli.prepare_worktree(
                repo_dir=repo,
                task_id="bump-value",
                goal="Set app.VALUE = 2",
                owned_files=["src/app.py"],
                forbidden_files=["config.toml"],
                verify_cmd=f'"{sys.executable}" -m unittest test_app.py',
                worktree_root=wt_root,
            )
            wt = Path(prep["worktree"])
            self.assertTrue((wt / ".handoff" / "HANDOFF_BRIEF.md").exists())

            # In-scope edit passes review + verification command
            (wt / "src" / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
            ok_review = handoff_cli.review_worktree(wt, run_verify=True)
            self.assertTrue(ok_review["passed"], ok_review)
            self.assertEqual(ok_review["changed_files"], ["src/app.py"])
            self.assertEqual(ok_review["out_of_scope"], [])
            self.assertEqual(ok_review["verify_exit_code"], 0)

            # Out-of-scope + forbidden edit fails review
            (wt / "config.toml").write_text("locked = false\n", encoding="utf-8")
            bad_review = handoff_cli.review_worktree(wt, run_verify=False)
            self.assertFalse(bad_review["passed"])
            self.assertEqual(bad_review["out_of_scope"], ["config.toml"])
            self.assertEqual(bad_review["forbidden_hits"], ["config.toml"])

            # Cleanup removes worktree and worker branch cleanly
            cln = handoff_cli.cleanup_worktree(
                repo_dir=repo,
                task_id="bump-value",
                worktree_path=wt,
                delete_branch=True,
            )
            self.assertFalse(wt.exists())
            self.assertTrue(cln["branch_deleted"])


if __name__ == "__main__":
    unittest.main()
