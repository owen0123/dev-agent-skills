#!/usr/bin/env python3
"""Static AST auditor for ML/DL Python scripts and Jupyter notebooks (.ipynb).

Detects common data leakage traps, evaluation metric pitfalls, PyTorch loop
bugs, and missing reproducibility seeds using only the Python standard library.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

PREPROCESSORS = {
    "StandardScaler",
    "MinMaxScaler",
    "RobustScaler",
    "MaxAbsScaler",
    "Normalizer",
    "SimpleImputer",
    "KNNImputer",
    "TfidfVectorizer",
    "CountVectorizer",
    "OneHotEncoder",
    "OrdinalEncoder",
    "LabelEncoder",
    "PCA",
    "SelectKBest",
}

TEST_VAR_NAMES = {"x_test", "val_x", "x_val", "test_x", "x_dev"}

EVAL_FUNC_KEYWORDS = ("eval", "val", "test", "predict", "infer")

COMPANION_METRICS = {
    "f1_score",
    "roc_auc_score",
    "average_precision_score",
    "precision_recall_fscore_support",
    "classification_report",
}

SEVERITY_ORDER = {"CRITICAL": 3, "WARNING": 2, "INFO": 1}


@dataclass
class Finding:
    rule_id: str
    severity: str
    file: str
    cell: int | None
    line: int
    message: str
    fix: str

    def to_dict(self) -> dict:
        return asdict(self)


def _get_call_name(node: ast.Call) -> str:
    """Return dotted or simple function/method name from a Call AST node."""
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def _get_full_attr(node: ast.AST) -> str:
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    return ".".join(reversed(parts))


def _strip_ipython_magics(source: str) -> str:
    """Replace IPython line/cell magics and shell escapes with blank comments."""
    cleaned: list[str] = []
    for line in source.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("%", "!", "?")):
            cleaned.append("# [magic stripped]")
        else:
            cleaned.append(line)
    return "\n".join(cleaned)


def _extract_code_units(path: Path) -> list[tuple[int | None, str]]:
    """Return list of (cell_index_or_None, python_source) units for a file."""
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".ipynb":
        try:
            nb = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid notebook JSON in {path}: {exc}") from exc
        units: list[tuple[int | None, str]] = []
        for idx, cell in enumerate(nb.get("cells", [])):
            if cell.get("cell_type") != "code":
                continue
            raw_src = cell.get("source", "")
            src = "".join(raw_src) if isinstance(raw_src, list) else str(raw_src)
            units.append((idx, _strip_ipython_magics(src)))
        return units
    return [(None, text)]


class _UnitScanner(ast.NodeVisitor):
    """Collects calls, variable bindings, and context flags inside one code unit."""

    def __init__(self, cell: int | None) -> None:
        self.cell = cell
        self.preprocessor_vars: set[str] = set()
        self.split_lines: list[int] = []
        self.pre_split_fit_transforms: list[tuple[int, str]] = []
        self.test_fit_transforms: list[tuple[int, str]] = []
        self.splits_without_random_state: list[int] = []
        self.accuracy_calls: list[int] = []
        self.has_companion_metric = False
        self.uses_ml_libs = False
        self.has_seed_setup = False
        self.func_backward_lines: list[int] = []
        self.module_backward_lines: list[int] = []
        self.has_zero_grad = False
        self.eval_funcs_without_no_grad: list[tuple[int, str]] = []
        self._func_stack: list[ast.FunctionDef | ast.AsyncFunctionDef] = []

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            top = alias.name.split(".")[0]
            if top in {"sklearn", "torch"}:
                self.uses_ml_libs = True
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module:
            top = node.module.split(".")[0]
            if top in {"sklearn", "torch"}:
                self.uses_ml_libs = True
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        if isinstance(node.value, ast.Call):
            cname = _get_call_name(node.value)
            if cname in PREPROCESSORS:
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        self.preprocessor_vars.add(target.id)
        self.generic_visit(node)

    def _func_has_no_grad(self, func_node: ast.AST) -> bool:
        for sub in ast.walk(func_node):
            if isinstance(sub, ast.Call):
                full = _get_full_attr(sub.func)
                if full.endswith("no_grad") or full.endswith("inference_mode"):
                    return True
            if isinstance(sub, ast.Name) and sub.id in {"no_grad", "inference_mode"}:
                return True
        return False

    def _func_has_zero_grad(self, func_node: ast.AST) -> bool:
        for sub in ast.walk(func_node):
            if isinstance(sub, ast.Call) and _get_call_name(sub) == "zero_grad":
                return True
        return False

    def _func_has_forward_call(self, func_node: ast.AST) -> bool:
        for sub in ast.walk(func_node):
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name):
                if sub.func.id in {"model", "net", "network"} or sub.func.id.endswith(
                    "_model"
                ):
                    return True
        return False

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._check_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._check_function(node)

    def _check_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        fname_lower = node.name.lower()
        if any(kw in fname_lower for kw in EVAL_FUNC_KEYWORDS):
            if self._func_has_forward_call(node) and not self._func_has_no_grad(node):
                self.eval_funcs_without_no_grad.append((node.lineno, node.name))
        self._func_stack.append(node)
        self.generic_visit(node)
        self._func_stack.pop()

    def visit_Call(self, node: ast.Call) -> None:
        name = _get_call_name(node)
        full = _get_full_attr(node.func)

        if name in COMPANION_METRICS:
            self.has_companion_metric = True
        if name == "accuracy_score":
            self.accuracy_calls.append(node.lineno)

        if name in {"manual_seed", "seed"} or any(
            kw.arg in {"random_state", "seed"} for kw in node.keywords
        ):
            self.has_seed_setup = True

        if name == "train_test_split":
            self.split_lines.append(node.lineno)
            if not any(kw.arg == "random_state" for kw in node.keywords):
                self.splits_without_random_state.append(node.lineno)

        if name == "zero_grad":
            self.has_zero_grad = True

        if name == "backward":
            enclosing = self._func_stack[-1] if self._func_stack else None
            if enclosing is not None:
                if not self._func_has_zero_grad(enclosing):
                    self.func_backward_lines.append(node.lineno)
            else:
                self.module_backward_lines.append(node.lineno)

        if name == "fit_transform":
            is_preproc_inline = (
                isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Call)
                and _get_call_name(node.func.value) in PREPROCESSORS
            )
            receiver_var = (
                node.func.value.id
                if isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                else ""
            )
            if is_preproc_inline or receiver_var in self.preprocessor_vars:
                self.pre_split_fit_transforms.append(
                    (node.lineno, full or "preprocessor.fit_transform")
                )
            for arg in node.args:
                if isinstance(arg, ast.Name) and arg.id.lower() in TEST_VAR_NAMES:
                    self.test_fit_transforms.append((node.lineno, arg.id))

        self.generic_visit(node)


def audit_source(
    source: str, filename: str = "<string>", cell: int | None = None
) -> list[Finding]:
    """Audit a single Python source string and return findings."""
    tree = ast.parse(source, filename=filename)
    scanner = _UnitScanner(cell=cell)
    scanner.visit(tree)
    return _collect_findings_from_scanners([scanner], filename)


def _collect_findings_from_scanners(
    scanners: list[_UnitScanner], filename: str
) -> list[Finding]:
    findings: list[Finding] = []

    all_splits: list[tuple[int, int]] = []
    for idx, sc in enumerate(scanners):
        for line in sc.split_lines:
            all_splits.append((idx, line))

    has_companion_global = any(sc.has_companion_metric for sc in scanners)
    has_seed_global = any(sc.has_seed_setup for sc in scanners)
    uses_ml_global = any(sc.uses_ml_libs for sc in scanners)

    for idx, sc in enumerate(scanners):
        first_split_pos = all_splits[0] if all_splits else None

        for line, call_desc in sc.pre_split_fit_transforms:
            if first_split_pos is not None and (idx, line) < first_split_pos:
                findings.append(
                    Finding(
                        rule_id="ML001",
                        severity="CRITICAL",
                        file=filename,
                        cell=sc.cell,
                        line=line,
                        message=(
                            f"Data leakage: '{call_desc}' runs before "
                            "train_test_split()."
                        ),
                        fix=(
                            "Fit preprocessing only on X_train or wrap inside "
                            "sklearn.pipeline.Pipeline."
                        ),
                    )
                )

        for line, var_name in sc.test_fit_transforms:
            findings.append(
                Finding(
                    rule_id="ML001",
                    severity="CRITICAL",
                    file=filename,
                    cell=sc.cell,
                    line=line,
                    message=(
                        f"Data leakage: fit_transform() called on validation/test "
                        f"variable '{var_name}'."
                    ),
                    fix="Call .transform() on test/validation data using the train-fitted transformer.",
                )
            )

        for line in sc.splits_without_random_state:
            findings.append(
                Finding(
                    rule_id="ML002",
                    severity="WARNING",
                    file=filename,
                    cell=sc.cell,
                    line=line,
                    message="train_test_split() called without random_state.",
                    fix="Pass random_state=42 (and stratify=y for classification).",
                )
            )

        if not has_companion_global:
            for line in sc.accuracy_calls:
                findings.append(
                    Finding(
                        rule_id="ML003",
                        severity="WARNING",
                        file=filename,
                        cell=sc.cell,
                        line=line,
                        message=(
                            "accuracy_score() used without F1, ROC-AUC, PR-AUC, "
                            "or classification_report."
                        ),
                        fix="Add f1_score / roc_auc_score / classification_report to catch class imbalance.",
                    )
                )

        bad_backward_lines = list(sc.func_backward_lines)
        if not sc.has_zero_grad:
            bad_backward_lines.extend(sc.module_backward_lines)
        for line in bad_backward_lines:
            findings.append(
                Finding(
                    rule_id="ML004",
                    severity="CRITICAL",
                    file=filename,
                    cell=sc.cell,
                    line=line,
                    message="loss.backward() called without zero_grad() in scope.",
                    fix="Call optimizer.zero_grad(set_to_none=True) before loss.backward().",
                )
            )

        for line, fname in sc.eval_funcs_without_no_grad:
            findings.append(
                Finding(
                    rule_id="ML005",
                    severity="WARNING",
                    file=filename,
                    cell=sc.cell,
                    line=line,
                    message=(
                        f"Evaluation function '{fname}' runs forward pass without "
                        "torch.no_grad() or torch.inference_mode()."
                    ),
                    fix="Wrap evaluation forward passes in `with torch.inference_mode():`.",
                )
            )

    if uses_ml_global and not has_seed_global:
        first_cell = scanners[0].cell if scanners else None
        findings.append(
            Finding(
                rule_id="ML006",
                severity="INFO",
                file=filename,
                cell=first_cell,
                line=1,
                message="ML script/notebook sets no random_state or manual_seed.",
                fix="Pin random_state / torch.manual_seed for reproducible experiments.",
            )
        )

    return findings


def audit_file(path: Path) -> list[Finding]:
    """Audit a .py or .ipynb file and return structured Findings."""
    units = _extract_code_units(path)
    scanners: list[_UnitScanner] = []
    for cell, src in units:
        try:
            tree = ast.parse(src, filename=str(path))
        except SyntaxError as exc:
            loc_cell = f" cell {cell}" if cell is not None else ""
            raise ValueError(f"Syntax error in {path}{loc_cell}: {exc}") from exc
        sc = _UnitScanner(cell=cell)
        sc.visit(tree)
        scanners.append(sc)
    return _collect_findings_from_scanners(scanners, str(path))


def audit_path(target: Path) -> list[Finding]:
    """Audit a single file or recursively scan all .py/.ipynb files in a dir."""
    if target.is_file():
        return audit_file(target)
    findings: list[Finding] = []
    files: Iterable[Path] = sorted(
        p
        for p in target.rglob("*")
        if p.is_file()
        and p.suffix.lower() in {".py", ".ipynb"}
        and ".git" not in p.parts
        and "__pycache__" not in p.parts
    )
    for fpath in files:
        findings.extend(audit_file(fpath))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Static ML/DL leakage, metric, and reproducibility auditor."
    )
    parser.add_argument("target", help="Path to a .py, .ipynb, or directory.")
    parser.add_argument(
        "--json", action="store_true", help="Emit JSON findings array."
    )
    parser.add_argument(
        "--fail-on",
        choices=["critical", "warning", "info"],
        default=None,
        help="Exit non-zero if any finding meets or exceeds this severity.",
    )
    args = parser.parse_args(argv)

    target = Path(args.target)
    if not target.exists():
        print(f"Error: target not found: {target}", file=sys.stderr)
        return 2

    findings = audit_path(target)
    if args.json:
        print(json.dumps([f.to_dict() for f in findings], indent=2))
    else:
        if not findings:
            print(f"[PASS] No ML hygiene issues detected in {target}.")
        else:
            for f in findings:
                cell_part = f":cell={f.cell}" if f.cell is not None else ""
                print(
                    f"[{f.severity}] {f.rule_id} {f.file}{cell_part}:L{f.line} - "
                    f"{f.message} | Fix: {f.fix}"
                )

    if args.fail_on:
        threshold = SEVERITY_ORDER[args.fail_on.upper()]
        if any(SEVERITY_ORDER[f.severity] >= threshold for f in findings):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
