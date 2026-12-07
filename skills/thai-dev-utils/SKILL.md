---
name: thai-dev-utils
description: Build and validate Thailand-specific software integrations accurately—PromptPay EMVCo QR payloads with CRC-16, Thai 13-digit National ID checksums, Buddhist Era (B.E./พ.ศ.) dates, and LINE Messaging API Flex JSON.
---

# Thai Dev Utils

Agents frequently hallucinate PromptPay EMVCo TLV lengths, compute wrong CRC-16 checksums, apply double `+543` Buddhist Era year offsets, or invent invalid LINE Flex JSON keys like `children`. Never calculate checksums or dates mentally — use `scripts/thai_dev_cli.py` and [references/thai-specs.md](references/thai-specs.md).

## Workflows

### 1. PromptPay EMVCo QR Payloads
Generate or verify PromptPay payloads via CLI:
```bash
python skills/thai-dev-utils/scripts/thai_dev_cli.py promptpay generate --target 0800000000 --amount 150
python skills/thai-dev-utils/scripts/thai_dev_cli.py promptpay verify "<payload>"
```
Rules:
- Mobile (`0XXXXXXXXX`): tag `29` sub-tag `01` with prefix `0066` and leading `0` stripped (`0066800000000`).
- National ID / Tax ID (`13` digits): sub-tag `02`. e-Wallet (`15` digits): sub-tag `03`.
- Currency (`53`) is always `764` (THB); Country (`58`) is always `TH`.
- Tag `63` (`6304` + 4 uppercase hex chars) uses **CRC-16/CCITT-FALSE** (`poly=0x1021`, `init=0xFFFF`).

### 2. Thai 13-Digit National ID Validation
Validate format + Mod-11 check digit:
```bash
python skills/thai-dev-utils/scripts/thai_dev_cli.py thai-id verify 1234567890121
```
Remember: **only** use obviously fake synthetic IDs (such as `1234567890121`) in code, tests, and docs. Never store real citizen IDs in logs or source files.

### 3. Buddhist Era (พ.ศ. / B.E.) <-> C.E. Dates
Convert safely without double-shifting or leap-year bugs (`2567` B.E. == `2024` C.E. leap year):
```bash
python skills/thai-dev-utils/scripts/thai_dev_cli.py be-date to-ce 2567-02-29
python skills/thai-dev-utils/scripts/thai_dev_cli.py be-date to-be 2024-02-29
```

### 4. LINE Messaging API Flex Message JSON
Validate Flex Message JSON (`flex` wrapper or `bubble`/`carousel` container) before returning code to the user:
```bash
python skills/thai-dev-utils/scripts/thai_dev_cli.py line-flex validate path/to/flex.json
```
Always ensure boxes use `contents` (never `children`) with valid `layout` (`horizontal`, `vertical`, `baseline`), and `altText` <= 400 characters.
