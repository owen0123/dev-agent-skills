#!/usr/bin/env python3
"""Publication-grade plotting utilities, plot script linter, and LaTeX booktabs exporter.

All linting and LaTeX formatting utilities rely strictly on the Python standard library.
Matplotlib is imported lazily only inside plotting functions.
"""

from __future__ import annotations

import argparse
import ast
import csv
import io
import json
import sys
from pathlib import Path
from typing import Iterable

OKABE_ITO = {
    "blue": "#0072B2",
    "vermilion": "#D55E00",
    "green": "#009E73",
    "purple": "#CC79A7",
    "orange": "#E69F00",
    "sky": "#56B4E9",
    "gray": "#6B7280",
    "ink": "#111827",
}

OKABE_ITO_CYCLE = [
    "#0072B2",
    "#D55E00",
    "#009E73",
    "#CC79A7",
    "#E69F00",
    "#56B4E9",
]

PUB_RCPARAMS = {
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
    "font.size": 10,
    "axes.titlesize": 11.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 10,
    "axes.labelcolor": "#111827",
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.85,
    "axes.edgecolor": "#374151",
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.color": "#D1D5DB",
    "grid.linestyle": "--",
    "grid.linewidth": 0.6,
    "grid.alpha": 0.65,
    "legend.frameon": False,
    "legend.fontsize": 9,
    "figure.facecolor": "#FFFFFF",
    "axes.facecolor": "#FFFFFF",
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
}

BAD_COLORMAPS = {"jet", "rainbow", "hsv", "gist_rainbow", "nipy_spectral"}


def lint_plot_script(source: str, filename: str = "<string>") -> list[dict]:
    """Lint a Python plotting script for common visual slop anti-patterns."""
    tree = ast.parse(source, filename=filename)
    findings: list[dict] = []

    has_plot_call = False
    has_xlabel = False
    has_ylabel = False
    has_savefig = False
    show_lines: list[int] = []

    plot_funcs = {"plot", "bar", "barh", "scatter", "hist", "imshow", "heatmap", "boxplot", "violinplot"}

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value.lower() in BAD_COLORMAPS:
                findings.append(
                    {
                        "rule_id": "PLT001",
                        "severity": "WARNING",
                        "file": filename,
                        "line": node.lineno,
                        "message": f"Non-perceptual colormap '{node.value}' distorts perception and fails colorblind checks.",
                        "fix": "Use 'viridis', 'cividis', or Okabe-Ito discrete colors.",
                    }
                )
        if not isinstance(node, ast.Call):
            continue

        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else (func.id if isinstance(func, ast.Name) else "")

        if name in plot_funcs:
            has_plot_call = True
        if name in {"xlabel", "set_xlabel", "set"}:
            if name == "set":
                for kw in node.keywords:
                    if kw.arg == "xlabel":
                        has_xlabel = True
                    if kw.arg == "ylabel":
                        has_ylabel = True
            else:
                has_xlabel = True
        if name in {"ylabel", "set_ylabel"}:
            has_ylabel = True

        if name == "pie":
            has_plot_call = True
            findings.append(
                {
                    "rule_id": "PLT002",
                    "severity": "WARNING",
                    "file": filename,
                    "line": node.lineno,
                    "message": "Pie chart detected (poor angle/area comparison).",
                    "fix": "Use a sorted horizontal bar chart (`ax.barh`) with direct value labels.",
                }
            )

        if name == "savefig":
            has_savefig = True
            kw_map = {kw.arg: kw.value for kw in node.keywords if kw.arg}
            if "dpi" in kw_map and isinstance(kw_map["dpi"], ast.Constant):
                dpi_val = kw_map["dpi"].value
                if isinstance(dpi_val, (int, float)) and dpi_val < 200:
                    findings.append(
                        {
                            "rule_id": "PLT004",
                            "severity": "WARNING",
                            "file": filename,
                            "line": node.lineno,
                            "message": f"Low export resolution dpi={dpi_val} (< 200).",
                            "fix": "Set dpi=300 (or export SVG) and pass bbox_inches='tight'.",
                        }
                    )
            is_png = (
                node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and node.args[0].value.lower().endswith(".png")
            )
            if is_png and "bbox_inches" not in kw_map:
                findings.append(
                    {
                        "rule_id": "PLT004",
                        "severity": "INFO",
                        "file": filename,
                        "line": node.lineno,
                        "message": "savefig() writes PNG without bbox_inches='tight'.",
                        "fix": "Pass bbox_inches='tight' so labels are never clipped.",
                    }
                )

        if name == "show":
            show_lines.append(node.lineno)

    if has_plot_call and (not has_xlabel or not has_ylabel):
        missing = [
            lbl
            for lbl, present in (("xlabel", has_xlabel), ("ylabel", has_ylabel))
            if not present
        ]
        findings.append(
            {
                "rule_id": "PLT003",
                "severity": "WARNING",
                "file": filename,
                "line": 1,
                "message": f"Missing axis label(s): {', '.join(missing)}.",
                "fix": "Explicitly label axes with units via ax.set_xlabel() / ax.set_ylabel().",
            }
        )

    if show_lines and not has_savefig:
        findings.append(
            {
                "rule_id": "PLT005",
                "severity": "INFO",
                "file": filename,
                "line": show_lines[0],
                "message": "plt.show() called without plt.savefig() in script.",
                "fix": "Save crisp SVG/PNG outputs with fig.savefig(..., dpi=300, bbox_inches='tight').",
            }
        )

    return findings


def _escape_latex(text: str) -> str:
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
    }
    return "".join(replacements.get(ch, ch) for ch in text)


def _try_float(val: str) -> float | None:
    try:
        return float(val.strip().rstrip("%"))
    except ValueError:
        return None


def csv_to_booktabs_latex(
    csv_text: str,
    caption: str = "",
    label: str = "",
    bold_max_cols: Iterable[str] | None = None,
    bold_min_cols: Iterable[str] | None = None,
) -> str:
    """Convert CSV text to a clean LaTeX booktabs table with best-value bolding."""
    reader = list(csv.reader(io.StringIO(csv_text.strip())))
    if not reader:
        raise ValueError("CSV input is empty.")
    headers = [h.strip() for h in reader[0]]
    rows = [[cell.strip() for cell in row] for row in reader[1:] if any(row)]
    if not rows:
        raise ValueError("CSV must contain at least one data row.")

    bold_max = set(bold_max_cols or [])
    bold_min = set(bold_min_cols or [])

    best_indices: dict[int, set[int]] = {}
    for col_idx, col_name in enumerate(headers):
        nums = [(r_idx, _try_float(row[col_idx])) for r_idx, row in enumerate(rows) if col_idx < len(row)]
        valid = [(r_idx, v) for r_idx, v in nums if v is not None]
        if not valid:
            continue
        if col_name in bold_max:
            target = max(v for _, v in valid)
            best_indices[col_idx] = {r_idx for r_idx, v in valid if v == target}
        elif col_name in bold_min:
            target = min(v for _, v in valid)
            best_indices[col_idx] = {r_idx for r_idx, v in valid if v == target}

    # Alignment: left for first col or text columns, right for numeric columns
    col_specs: list[str] = []
    for col_idx in range(len(headers)):
        all_num = all(
            _try_float(row[col_idx]) is not None
            for row in rows
            if col_idx < len(row)
        )
        col_specs.append("r" if col_idx > 0 and all_num else "l")

    lines = [
        r"\begin{table}[t]",
        r"\centering",
    ]
    if caption:
        lines.append(rf"\caption{{{_escape_latex(caption)}}}")
    if label:
        lines.append(rf"\label{{{_escape_latex(label)}}}")
    lines.append(rf"\begin{{tabular}}{{{''.join(col_specs)}}}")
    lines.append(r"\toprule")
    lines.append(" & ".join(rf"\textbf{{{_escape_latex(h)}}}" for h in headers) + r" \\")
    lines.append(r"\midrule")

    for r_idx, row in enumerate(rows):
        cells: list[str] = []
        for col_idx in range(len(headers)):
            raw = row[col_idx] if col_idx < len(row) else ""
            escaped = _escape_latex(raw)
            if r_idx in best_indices.get(col_idx, set()):
                cells.append(rf"\textbf{{{escaped}}}")
            else:
                cells.append(escaped)
        lines.append(" & ".join(cells) + r" \\")

    lines.extend([r"\bottomrule", r"\end{tabular}", r"\end{table}"])
    return "\n".join(lines)


def apply_pub_style() -> None:
    """Apply publication-grade Matplotlib rcParams lazily."""
    import matplotlib

    matplotlib.rcParams.update(PUB_RCPARAMS)


def generate_demo_comparison(output_path: str | Path) -> Path:
    """Render a side-by-side Before (Slop) vs After (Publication) PNG visual."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    models = ["Majority Baseline", "Logistic Reg.", "Random Forest", "Gradient Boosted", "Fine-tuned Model"]
    scores = [0.512, 0.784, 0.841, 0.879, 0.914]
    y_pos = np.arange(len(models))

    fig, (ax_bad, ax_good) = plt.subplots(1, 2, figsize=(11.5, 4.4), gridspec_kw={"wspace": 0.42})

    # LEFT: Classic Matplotlib slop (vertical cramped bars, rainbow jet colors, redundant box, un-sorted clutter)
    bad_colors = plt.cm.jet(np.linspace(0.1, 0.9, len(models)))
    ax_bad.bar(y_pos, scores, color=bad_colors, edgecolor="black", linewidth=1.2)
    ax_bad.set_xticks(y_pos)
    ax_bad.set_xticklabels(models, rotation=18, fontsize=8)
    ax_bad.set_ylim(0, 1.0)
    ax_bad.set_title("BEFORE: Default Matplotlib Slop", color="#B91C1C", fontsize=11, fontweight="bold")
    ax_bad.set_ylabel("score")
    ax_bad.legend(["Macro-F1 Score (Validation Split)"], loc="upper left", frameon=True)
    ax_bad.grid(True, linestyle="-", alpha=0.5, color="black")

    # RIGHT: Anti-Matplotlib-Slop craft (sorted horizontal bars, Okabe-Ito highlight, direct labels, clean axes)
    apply_pub_style()
    good_colors = [
        OKABE_ITO["blue"] if i == len(scores) - 1 else ("#9CA3AF" if i == 0 else "#CBD5E1")
        for i in range(len(scores))
    ]
    bars = ax_good.barh(y_pos, scores, color=good_colors, height=0.62, edgecolor="none")
    ax_good.set_yticks(y_pos)
    ax_good.set_yticklabels(models, fontsize=9.5, color="#111827")
    ax_good.set_xlim(0, 1.08)
    ax_good.set_xlabel("Macro-F1 Score (Higher is Better)", fontsize=9.5, color="#111827")
    ax_good.set_title("AFTER: Publication-Grade Craft (Okabe-Ito)", color="#0072B2", fontsize=11, fontweight="bold", loc="left", pad=12)
    ax_good.spines["top"].set_visible(False)
    ax_good.spines["right"].set_visible(False)
    ax_good.spines["left"].set_color("#374151")
    ax_good.spines["bottom"].set_color("#374151")
    ax_good.xaxis.grid(True, linestyle="--", alpha=0.45, color="#CBD5E1")
    ax_good.yaxis.grid(False)
    ax_good.set_axisbelow(True)

    for idx, (bar, val) in enumerate(zip(bars, scores)):
        weight = "bold" if idx == len(scores) - 1 else "normal"
        col = OKABE_ITO["blue"] if idx == len(scores) - 1 else "#374151"
        ax_good.text(
            val + 0.015,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.3f}",
            va="center",
            ha="left",
            fontsize=9,
            fontweight=weight,
            color=col,
        )

    fig.suptitle(
        "anti-matplotlib-slop: Eliminating Default Chart Clutter on Synthetic Benchmark Data",
        fontsize=12.5,
        fontweight="bold",
        color="#111827",
        y=1.02,
    )
    fig.savefig(out, dpi=220, bbox_inches="tight", facecolor="#FFFFFF")
    plt.close(fig)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Anti-Matplotlib-Slop CLI.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_lint = sub.add_parser("lint", help="Lint a Python plotting script.")
    p_lint.add_argument("script")
    p_lint.add_argument("--json", action="store_true")

    p_tex = sub.add_parser("latex-table", help="Convert CSV file to LaTeX booktabs table.")
    p_tex.add_argument("csv_file")
    p_tex.add_argument("--caption", default="")
    p_tex.add_argument("--label", default="")
    p_tex.add_argument("--bold-max", default="")
    p_tex.add_argument("--bold-min", default="")

    p_demo = sub.add_parser("demo", help="Generate before/after comparison plot PNG.")
    p_demo.add_argument("--out", default="assets/before_after_plot.png")

    args = parser.parse_args(argv)

    if args.cmd == "lint":
        path = Path(args.script)
        src = path.read_text(encoding="utf-8")
        issues = lint_plot_script(src, str(path))
        if args.json:
            print(json.dumps(issues, indent=2))
        elif not issues:
            print(f"[PASS] No plotting slop detected in {path}.")
        else:
            for item in issues:
                print(
                    f"[{item['severity']}] {item['rule_id']} {item['file']}:L{item['line']} - "
                    f"{item['message']} | Fix: {item['fix']}"
                )
        return 1 if any(i["severity"] == "WARNING" for i in issues) else 0

    if args.cmd == "latex-table":
        csv_text = Path(args.csv_file).read_text(encoding="utf-8")
        bold_max = [c.strip() for c in args.bold_max.split(",") if c.strip()]
        bold_min = [c.strip() for c in args.bold_min.split(",") if c.strip()]
        print(
            csv_to_booktabs_latex(
                csv_text,
                caption=args.caption,
                label=args.label,
                bold_max_cols=bold_max,
                bold_min_cols=bold_min,
            )
        )
        return 0

    if args.cmd == "demo":
        saved = generate_demo_comparison(args.out)
        print(f"Saved comparison figure to {saved}")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
