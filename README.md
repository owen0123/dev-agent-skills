# dev-agent-skills

A focused collection of practical, zero-dependency **AI Agent Skills** following the open [`SKILL.md`](https://skills.sh/) specification — backed by deterministic Python CLI tools and unit tests so coding agents verify instead of guessing.

## Quick Pick by Category

Install everything at once or pick only the category/skill you need:

```bash
npx skills add owen0123/dev-agent-skills
```

| Category | Skill | What It Solves | Install Individually |
|---|---|---|---|
| **AI / ML & Research** | [`ml-code-audit`](#1-ml-code-audit--mldl-hygiene--data-leakage-auditor) | Catch pre-split leakage, metric traps & PyTorch loop bugs in `.py`/`.ipynb` | `npx skills add owen0123/dev-agent-skills --skill ml-code-audit` |
| **AI / ML & Research** | [`clean-matplotlib`](#3-clean-matplotlib--publication-grade-charts--latex-tables) | Lint plot slop, apply Okabe-Ito palettes & export LaTeX `booktabs` tables | `npx skills add owen0123/dev-agent-skills --skill clean-matplotlib` |
| **Multi-Agent Workflows** | [`multi-agent-handoff`](#4-multi-agent-handoff--boss---worker-git-worktree-orchestrator) | Isolate worker edits in `git worktree` branches with scope/test verification | `npx skills add owen0123/dev-agent-skills --skill multi-agent-handoff` |
| **Thailand Dev** | [`thai-dev-utils`](#2-thai-dev-utils--thailand-developer-integration-helpers) | PromptPay EMVCo QR + CRC-16, Thai ID Mod-11, พ.ศ. dates & LINE Flex JSON | `npx skills add owen0123/dev-agent-skills --skill thai-dev-utils` |

> Compatible with Antigravity, Claude Code, Cursor, Codex, and Gemini CLI.

---

## Included Skills

### 1. `ml-code-audit` — ML/DL Hygiene & Data Leakage Auditor
Statically audits `.py` scripts and `.ipynb` Jupyter notebooks via Python `ast` before trusting any accuracy or F1 claim.

- **Detects:** Pre-split `.fit_transform()` leakage (`ML001`), `.fit_transform()` on test variables (`ML001`), missing `random_state` (`ML002`), accuracy-only evaluation without F1/ROC-AUC (`ML003`), PyTorch `.backward()` missing `zero_grad()` (`ML004`), eval loops missing `torch.no_grad()`/`inference_mode()` (`ML005`), and missing random seeds (`ML006`).
- **Usage:**
  ```bash
  python skills/ml-code-audit/scripts/audit_ml.py path/to/notebook.ipynb --fail-on critical
  ```

### 2. `thai-dev-utils` — Thailand Developer Integration Helpers
Stops coding agents from guessing PromptPay EMVCo TLV tags, botching CRC-16 checksums, double-converting Buddhist Era (พ.ศ.) years, or inventing invalid LINE Flex JSON keys.

- **Includes:** PromptPay static/dynamic QR payload generator & verifier (`CRC-16/CCITT-FALSE`), Thai 13-digit National ID Mod-11 validator, leap-year-safe B.E. (`+543`) <-> C.E. converter, and LINE Messaging API Flex Message schema validator.
- **Usage:**
  ```bash
  python skills/thai-dev-utils/scripts/thai_dev_cli.py promptpay generate --target 0800000000 --amount 150
  python skills/thai-dev-utils/scripts/thai_dev_cli.py be-date to-ce 2567-02-29
  python skills/thai-dev-utils/scripts/thai_dev_cli.py line-flex validate flex_payload.json
  ```

### 3. `clean-matplotlib` — Publication-Grade Charts & LaTeX Tables
Replaces cramped default Matplotlib charts and rainbow `jet` colormaps with clean, colorblind-safe **Okabe-Ito** plots, script linting, and paper-ready `booktabs` LaTeX tables.

![Before vs After Clean Matplotlib](assets/before_after_plot.png)

- **Usage:**
  ```bash
  python skills/clean-matplotlib/scripts/pub_style.py lint plot_results.py
  python skills/clean-matplotlib/scripts/pub_style.py latex-table results.csv --bold-max Macro_F1 --bold-min Latency_ms
  python skills/clean-matplotlib/scripts/pub_style.py demo --out assets/before_after_plot.png
  ```

### 4. `multi-agent-handoff` — Boss -> Worker Git Worktree Orchestrator
Lets a planner/boss agent safely delegate coding slices to external CLI workers (OpenCode, Aider, Codex, Gemini CLI, local LLMs) without file collisions or unverified diffs.

- **Workflow:** `prepare` isolated `git worktree` + `.handoff/HANDOFF_BRIEF.md` -> dispatch worker inside worktree -> `review --run-verify` to check `owned_files` / `forbidden_files` scope & run tests -> `cleanup`.
- **Usage:**
  ```bash
  python skills/multi-agent-handoff/scripts/handoff_cli.py prepare --repo . --task-id auth-tests --owned tests/test_auth.py --verify "python -m unittest discover -s tests"
  python skills/multi-agent-handoff/scripts/handoff_cli.py review ../.repo-worktrees/auth-tests --run-verify
  python skills/multi-agent-handoff/scripts/handoff_cli.py cleanup --repo . --task-id auth-tests --delete-branch
  ```

---

## Development & Tests

All helper CLIs and unit tests require **Python 3.10+ standard library only** (`matplotlib`/`numpy` are optional and only imported when rendering figures).

```bash
python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
