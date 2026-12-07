---
name: multi-agent-handoff
description: Delegate coding tasks from a planner/boss model to external CLI workers (OpenCode, Aider, Codex, Gemini CLI, local LLMs) using isolated git worktrees, structured briefs, and diff/test verification.
---

# Multi-Agent Handoff

Use this skill when splitting a large coding task so a stronger planner model (**Boss**) handles architecture, scoping, and final review while external or cheaper CLI coding agents (**Workers**) implement isolated slices in parallel without overwriting each other's files.

See [references/orchestration-guide.md](references/orchestration-guide.md) for when Boss -> Worker delegation actually saves quota vs adds overhead, plus CLI invocation templates.

## 4-Step Boss -> Worker Protocol

### Step 1: Assign Non-Overlapping File Ownership
Never let two workers edit the same file concurrently. Split work by directory or module slice (`owned_files`), and explicitly list files the worker must not touch (`forbidden_files`, e.g., lockfiles or shared config).

### Step 2: Prepare an Isolated Git Worktree + Brief
Create an isolated branch (`worker/<task-id>`) and `.handoff/HANDOFF_BRIEF.md`:

```bash
python skills/multi-agent-handoff/scripts/handoff_cli.py prepare \
  --repo . \
  --task-id auth-tests \
  --goal "Add unit tests for token expiry and refresh edge cases" \
  --owned tests/test_auth.py \
  --forbidden pyproject.toml,src/auth/config.py \
  --verify "python -m unittest discover -s tests -v"
```

### Step 3: Dispatch the External Worker Inside the Worktree
Launch the worker CLI with its working directory set to the generated worktree path and instruct it to read `.handoff/HANDOFF_BRIEF.md` and run the verification command before reporting back.

### Step 4: Review Scope Boundaries & Run Verification Before Merging
Before cherry-picking or merging `worker/<task-id>` back into `main`:

```bash
python skills/multi-agent-handoff/scripts/handoff_cli.py review ../.repo-worktrees/auth-tests --run-verify
```

Reject or revert any edits listed under `out_of_scope` or `forbidden_hits`. Once `passed: true`, remove `.handoff/` if present, merge `worker/<task-id>`, and clean up:

```bash
python skills/multi-agent-handoff/scripts/handoff_cli.py cleanup --repo . --task-id auth-tests --delete-branch
```
