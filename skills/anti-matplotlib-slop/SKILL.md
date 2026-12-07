---
name: anti-matplotlib-slop
description: Eliminate default Matplotlib slop—enforce colorblind-safe Okabe-Ito palettes, restrained spines, clean typography, script linting, publication-grade SVG/PNG export, and LaTeX booktabs tables.
---

# Anti-Matplotlib-Slop

Default Matplotlib plots look like unedited homework: cramped legends, heavy 4-sided boxes, `jet`/rainbow colormaps, pie charts, and tiny unreadable fonts. Follow this craft guide and `scripts/pub_style.py` before saving any chart or results table.

## Visual Craft Rules

1. **Apply Publication Defaults First:** Import and call `apply_pub_style()` (or set the rcParams in [references/style-rules.md](references/style-rules.md)) so top/right spines stay off, gridlines sit faintly behind data, and DPI defaults to `200+`.
2. **Colorblind-Safe Palette Only:** Use the **Okabe-Ito** palette (`#0072B2`, `#D55E00`, `#009E73`, `#CC79A7`, `#E69F00`, `#56B4E9`, `#000000`). Never use `jet` or `rainbow`.
3. **Never Use Pie Charts:** Replace pie charts with sorted horizontal bar charts and direct value labels.
4. **Lint Plot Scripts Automatically:**
   ```bash
   python skills/anti-matplotlib-slop/scripts/pub_style.py lint path/to/plot.py
   ```
5. **Turn Benchmark CSVs Into Paper-Ready `booktabs` LaTeX Tables:**
   ```bash
   python skills/anti-matplotlib-slop/scripts/pub_style.py latex-table results.csv --bold-max F1,ROC_AUC --bold-min Latency_ms
   ```
6. **Generate Before/After Comparison Visual:**
   ```bash
   python skills/anti-matplotlib-slop/scripts/pub_style.py demo --out assets/before_after_plot.png
   ```
