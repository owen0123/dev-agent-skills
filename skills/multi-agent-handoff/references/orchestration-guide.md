# Multi-Agent Boss -> Worker Orchestration Guide

## Why Split Planner (Boss) from Implementer (Worker)?
Roughly 70–80% of coding-agent token usage comes from reading files, iterating on compile/test errors, and applying edits. Offloading well-scoped implementation tasks to a dedicated worker pool keeps your primary reasoning quota available for planning, debugging hard blockers, and final code review.

## When to Delegate vs. Do It Directly
- **Delegate when:** Tasks split cleanly along module/file boundaries (e.g., independent API endpoints, test suites, CLI subcommands, documentation passes) with an objective automated verification command.
- **Keep on one agent when:** A change requires tight cross-file architectural discovery, shared state refactoring across many modules, or quick 1–2 file fixes (handoff briefing overhead would cost more time than direct edits).

## Why `git worktree` Matters
Running two workers inside the same working directory guarantees file collisions, half-written edits, and broken test runs. `git worktree` creates separate working directories sharing the same `.git` object store in milliseconds:
- Every worker gets its own branch (`worker/<task-id>`) and filesystem workspace.
- Running verification tests in one worktree never blocks or pollutes another worker or your main branch.

## Example Worker Dispatch Templates (After `handoff_cli.py prepare`)
Run inside the printed `worktree` path:
- **OpenCode / Codex / Gemini CLI:** Point the worker at `.handoff/HANDOFF_BRIEF.md` as its sole task spec.
- **Aider:**
  `aider --read .handoff/HANDOFF_BRIEF.md <owned_files...> --message "Implement the brief in .handoff/HANDOFF_BRIEF.md and verify cleanly."`
- **Local LLM / Ollama Runners:** Pass `.handoff/HANDOFF_BRIEF.md` + contents of `owned_files` and run `review --run-verify` afterward.

## Do You Need Remote VMs / Tailscale Mesh?
For cloud API workers (DeepSeek, GLM, OpenAI, Anthropic, Gemini), running concurrent worktrees on a single machine already provides full parallelism without network orchestration overhead. Remote VMs only help when running heavy local GPU inference or isolated multi-hour test suites.
