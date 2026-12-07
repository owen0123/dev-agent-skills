# owen-agent-skills

A focused collection of practical, zero-dependency **AI Agent Skills** following the open [`SKILL.md`](https://skills.sh/) specification — backed by deterministic Python CLI tools and unit tests so coding agents verify instead of hallucinating.

## Install

Install any or all skills into Claude Code, Cursor, Antigravity, Codex, or Gemini CLI using the Skills CLI:

```bash
npx skills add owen0123/owen-agent-skills
```

Or install a single skill:

```bash
npx skills add owen0123/owen-agent-skills --skill ml-griller
```

---

## Included Skills

### 1. `ml-griller` — ML/DL Hygiene & Data Leakage Auditor
An opinionated senior ML reviewer skill that statically audits `.py` scripts and `.ipynb` Jupyter notebooks via Python `ast` before letting you trust a metric.

- **Detects:** Pre-split `.fit_transform()` leakage (`ML001`), `.fit_transform()` on test variables (`ML001`), missing `random_state` (`ML002`), accuracy-only evaluation without F1/ROC-AUC (`ML003`), PyTorch `.backward()` missing `zero_grad()` (`ML004`), eval loops missing `torch.no_grad()`/`inference_mode()` (`ML005`), and missing random seeds (`ML006`).
- **Usage:**
  ```bash
  python skills/ml-griller/scripts/audit_ml.py path/to/notebook.ipynb --fail-on critical
  ```

### 2. `thai-dev-kit` — Thailand Developer Integration Guardrails
Stops coding agents from guessing PromptPay EMVCo TLV tags, botching CRC-16 checksums, double-converting Buddhist Era (พ.ศ.) years, or inventing invalid LINE Flex JSON keys.

- **Includes:** PromptPay static/dynamic QR payload generator & verifier (`CRC-16/CCITT-FALSE`), Thai 13-digit National ID Mod-11 validator, leap-year-safe B.E. (`+543`) <-> C.E. converter, and LINE Messaging API Flex Message schema validator.
- **Usage:**
  ```bash
  python skills/thai-dev-kit/scripts/thai_dev_cli.py promptpay generate --target 0800000000 --amount 150
  python skills/thai-dev-kit/scripts/thai_dev_cli.py be-date to-ce 2567-02-29
  python skills/thai-dev-kit/scripts/thai_dev_cli.py line-flex validate flex_payload.json
  ```

### 3. `anti-matplotlib-slop` — Publication-Grade Charts & LaTeX Tables
Replaces cramped default Matplotlib charts and rainbow `jet` colormaps with clean, colorblind-safe **Okabe-Ito** plots, script linting, and paper-ready `booktabs` LaTeX tables.

![Before vs After Anti-Matplotlib-Slop](assets/before_after_plot.png)

- **Usage:**
  ```bash
  python skills/anti-matplotlib-slop/scripts/pub_style.py lint plot_results.py
  python skills/anti-matplotlib-slop/scripts/pub_style.py latex-table results.csv --bold-max Macro_F1 --bold-min Latency_ms
  python skills/anti-matplotlib-slop/scripts/pub_style.py demo --out assets/before_after_plot.png
  ```

---

## Development & Tests

All helper CLIs and unit tests require **Python 3.10+ standard library only** (`matplotlib`/`numpy` are optional and only imported when rendering figures).

```bash
python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
