#!/usr/bin/env python3
"""Zero-dependency git worktree & structured brief orchestrator for Boss -> Worker delegation."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

TASK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,39}$")


def validate_task_id(task_id: str) -> str:
    """Validate task identifier used for branch and worktree naming."""
    cleaned = task_id.strip()
    if not TASK_ID_RE.fullmatch(cleaned):
        raise ValueError(
            "Invalid task_id. Use 2-40 lowercase alphanumeric, '-', or '_' "
            "characters starting with a letter or digit."
        )
    return cleaned


def _split_csv_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def _run_git(cwd: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def render_brief(
    task_id: str,
    goal: str,
    owned_files: list[str],
    verify_cmd: str,
    constraints: list[str] | None = None,
    forbidden_files: list[str] | None = None,
) -> str:
    """Render a deterministic HANDOFF_BRIEF.md specification for a worker agent."""
    owned_block = "\n".join(f"- `{p}`" for p in owned_files) if owned_files else "- (Any scoped task files)"
    forbidden_block = (
        "\n".join(f"- `{p}`" for p in forbidden_files)
        if forbidden_files
        else "- None explicitly listed (still avoid unrelated shared files)."
    )
    extra_constraints = constraints or []
    constraints_block = "\n".join(f"- {c}" for c in extra_constraints) if extra_constraints else "- Keep changes minimal and consistent with existing codebase style."

    return f"""# Worker Handoff Brief: `{task_id}`

## Goal
{goal.strip()}

## Owned Files (Allowed Scope)
{owned_block}

## Forbidden Files (Do Not Modify)
{forbidden_block}

## Constraints & Guardrails
{constraints_block}
- Do NOT edit files outside `Owned Files`.
- Do NOT modify `.handoff/` metadata files.
- Report exact command output and modified files when done.

## Verification Command (Must Pass Before Reporting Done)
```bash
{verify_cmd.strip()}
```
"""


def _default_worktree_path(repo: Path, task_id: str, worktree_root: str | Path | None) -> Path:
    root = (
        Path(worktree_root).resolve()
        if worktree_root is not None
        else repo.parent / f".{repo.name}-worktrees"
    )
    return root / task_id


def prepare_worktree(
    repo_dir: str | Path,
    task_id: str,
    goal: str,
    owned_files: list[str],
    verify_cmd: str,
    base_ref: str = "HEAD",
    worktree_root: str | Path | None = None,
    constraints: list[str] | None = None,
    forbidden_files: list[str] | None = None,
) -> dict[str, str]:
    """Create an isolated git worktree branch and write HANDOFF_BRIEF.md + manifest.json."""
    tid = validate_task_id(task_id)
    repo = Path(repo_dir).resolve()
    rev = _run_git(repo, ["rev-parse", base_ref])
    if rev.returncode != 0:
        raise RuntimeError(f"Failed to resolve base_ref '{base_ref}': {rev.stderr.strip()}")
    base_commit = rev.stdout.strip()

    wt_path = _default_worktree_path(repo, tid, worktree_root)
    wt_path.parent.mkdir(parents=True, exist_ok=True)
    branch = f"worker/{tid}"

    add_res = _run_git(repo, ["worktree", "add", "-b", branch, str(wt_path), base_ref])
    if add_res.returncode != 0:
        raise RuntimeError(f"git worktree add failed: {add_res.stderr.strip()}")

    handoff_dir = wt_path / ".handoff"
    handoff_dir.mkdir(parents=True, exist_ok=True)

    brief_path = handoff_dir / "HANDOFF_BRIEF.md"
    brief_text = render_brief(
        task_id=tid,
        goal=goal,
        owned_files=owned_files,
        verify_cmd=verify_cmd,
        constraints=constraints,
        forbidden_files=forbidden_files,
    )
    brief_path.write_text(brief_text, encoding="utf-8")

    manifest_path = handoff_dir / "manifest.json"
    manifest = {
        "task_id": tid,
        "branch": branch,
        "base_commit": base_commit,
        "goal": goal,
        "owned_files": [p.replace("\\", "/").strip() for p in owned_files],
        "forbidden_files": [p.replace("\\", "/").strip() for p in (forbidden_files or [])],
        "verify_cmd": verify_cmd,
        "constraints": constraints or [],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return {
        "task_id": tid,
        "branch": branch,
        "worktree": str(wt_path),
        "brief_path": str(brief_path),
        "manifest_path": str(manifest_path),
    }


def _normalize_rel_path(path_str: str) -> str:
    cleaned = path_str.strip().strip('"').replace("\\", "/")
    if cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def _matches_pattern(rel_path: str, pattern: str) -> bool:
    pat = _normalize_rel_path(pattern).rstrip("/")
    if not pat:
        return False
    return rel_path == pat or rel_path.startswith(pat + "/")


def _is_ignored_path(norm: str) -> bool:
    if not norm or norm == ".handoff" or norm.startswith(".handoff/"):
        return True
    parts = norm.split("/")
    if "__pycache__" in parts or ".pytest_cache" in parts:
        return True
    return norm.endswith((".pyc", ".pyo"))


def _collect_changed_files(wt: Path, base_commit: str | None) -> list[str]:
    changed: set[str] = set()

    st = _run_git(wt, ["status", "--porcelain=v1", "-uall"])
    if st.returncode != 0:
        raise RuntimeError(f"git status failed in {wt}: {st.stderr.strip()}")
    for raw_line in st.stdout.splitlines():
        if len(raw_line) < 4:
            continue
        path_part = raw_line[3:]
        if " -> " in path_part:
            path_part = path_part.split(" -> ", 1)[1]
        norm = _normalize_rel_path(path_part)
        if _is_ignored_path(norm):
            continue
        changed.add(norm)

    if base_commit:
        df = _run_git(wt, ["diff", "--name-only", f"{base_commit}..HEAD"])
        if df.returncode == 0:
            for raw_line in df.stdout.splitlines():
                norm = _normalize_rel_path(raw_line)
                if _is_ignored_path(norm):
                    continue
                changed.add(norm)

    return sorted(changed)


def review_worktree(worktree_dir: str | Path, run_verify: bool = False) -> dict[str, Any]:
    """Audit changed files inside a worker worktree against scope and optionally run verify_cmd."""
    wt = Path(worktree_dir).resolve()
    manifest_path = wt / ".handoff" / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing handoff manifest: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    owned_files: list[str] = manifest.get("owned_files", [])
    forbidden_files: list[str] = manifest.get("forbidden_files", [])
    verify_cmd: str = manifest.get("verify_cmd", "")
    base_commit: str | None = manifest.get("base_commit")

    changed_files = _collect_changed_files(wt, base_commit)

    out_of_scope: list[str] = []
    if owned_files:
        out_of_scope = [
            f for f in changed_files if not any(_matches_pattern(f, pat) for pat in owned_files)
        ]

    forbidden_hits = [
        f for f in changed_files if any(_matches_pattern(f, pat) for pat in forbidden_files)
    ]

    verify_exit_code: int | None = None
    verify_output = ""
    if run_verify and verify_cmd:
        proc = subprocess.run(
            verify_cmd,
            shell=True,
            cwd=str(wt),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        verify_exit_code = proc.returncode
        verify_output = (proc.stdout + "\n" + proc.stderr).strip()

    passed = (
        len(out_of_scope) == 0
        and len(forbidden_hits) == 0
        and verify_exit_code in (None, 0)
    )

    return {
        "task_id": manifest.get("task_id"),
        "branch": manifest.get("branch"),
        "changed_files": changed_files,
        "out_of_scope": out_of_scope,
        "forbidden_hits": forbidden_hits,
        "verify_exit_code": verify_exit_code,
        "verify_output": verify_output,
        "passed": passed,
    }


def cleanup_worktree(
    repo_dir: str | Path,
    task_id: str,
    worktree_path: str | Path | None = None,
    delete_branch: bool = False,
    worktree_root: str | Path | None = None,
) -> dict[str, Any]:
    """Remove an isolated worker worktree and optionally delete its branch."""
    tid = validate_task_id(task_id)
    repo = Path(repo_dir).resolve()
    wt = (
        Path(worktree_path).resolve()
        if worktree_path is not None
        else _default_worktree_path(repo, tid, worktree_root)
    )

    rm_res = _run_git(repo, ["worktree", "remove", "--force", str(wt)])
    if rm_res.returncode != 0:
        raise RuntimeError(f"git worktree remove failed: {rm_res.stderr.strip()}")
    _run_git(repo, ["worktree", "prune"])

    branch = f"worker/{tid}"
    branch_deleted = False
    if delete_branch:
        br_res = _run_git(repo, ["branch", "-D", branch])
        if br_res.returncode != 0:
            raise RuntimeError(f"git branch -D failed: {br_res.stderr.strip()}")
        branch_deleted = True

    return {
        "task_id": tid,
        "removed_worktree": str(wt),
        "branch": branch,
        "branch_deleted": branch_deleted,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Boss -> Worker git worktree handoff & verification CLI."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_brief = sub.add_parser("brief", help="Print a structured HANDOFF_BRIEF.md.")
    p_brief.add_argument("--task-id", required=True)
    p_brief.add_argument("--goal", required=True)
    p_brief.add_argument("--owned", default="")
    p_brief.add_argument("--forbidden", default="")
    p_brief.add_argument("--verify", required=True)
    p_brief.add_argument("--constraint", action="append", default=[])

    p_prep = sub.add_parser("prepare", help="Create isolated worktree + handoff files.")
    p_prep.add_argument("--repo", default=".")
    p_prep.add_argument("--task-id", required=True)
    p_prep.add_argument("--goal", required=True)
    p_prep.add_argument("--owned", default="")
    p_prep.add_argument("--forbidden", default="")
    p_prep.add_argument("--verify", required=True)
    p_prep.add_argument("--base-ref", default="HEAD")
    p_prep.add_argument("--worktree-root", default=None)
    p_prep.add_argument("--constraint", action="append", default=[])

    p_rev = sub.add_parser("review", help="Review scope & optionally run verify command.")
    p_rev.add_argument("worktree")
    p_rev.add_argument("--run-verify", action="store_true")

    p_cln = sub.add_parser("cleanup", help="Remove worker worktree (and optional branch).")
    p_cln.add_argument("--repo", default=".")
    p_cln.add_argument("--task-id", required=True)
    p_cln.add_argument("--worktree", default=None)
    p_cln.add_argument("--worktree-root", default=None)
    p_cln.add_argument("--delete-branch", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "brief":
            tid = validate_task_id(args.task_id)
            print(
                render_brief(
                    task_id=tid,
                    goal=args.goal,
                    owned_files=_split_csv_list(args.owned),
                    verify_cmd=args.verify,
                    constraints=args.constraint,
                    forbidden_files=_split_csv_list(args.forbidden),
                )
            )
            return 0

        if args.cmd == "prepare":
            info = prepare_worktree(
                repo_dir=args.repo,
                task_id=args.task_id,
                goal=args.goal,
                owned_files=_split_csv_list(args.owned),
                verify_cmd=args.verify,
                base_ref=args.base_ref,
                worktree_root=args.worktree_root,
                constraints=args.constraint,
                forbidden_files=_split_csv_list(args.forbidden),
            )
            print(json.dumps(info, indent=2))
            return 0

        if args.cmd == "review":
            report = review_worktree(args.worktree, run_verify=args.run_verify)
            print(json.dumps(report, indent=2))
            return 0 if report["passed"] else 1

        if args.cmd == "cleanup":
            res = cleanup_worktree(
                repo_dir=args.repo,
                task_id=args.task_id,
                worktree_path=args.worktree,
                delete_branch=args.delete_branch,
                worktree_root=args.worktree_root,
            )
            print(json.dumps(res, indent=2))
            return 0
    except (ValueError, RuntimeError, FileNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
