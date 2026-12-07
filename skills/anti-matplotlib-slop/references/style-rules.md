# Publication Chart & Table Style Rules

## Okabe-Ito Colorblind-Safe Palette
| Role | Name | Hex |
|---|---|---|
| Primary / Proposed | Blue | `#0072B2` |
| Accent / Highlight | Vermilion | `#D55E00` |
| Positive / Target | Bluish Green | `#009E73` |
| Secondary | Reddish Purple | `#CC79A7` |
| Warning / Attention | Orange | `#E69F00` |
| Reference / Light | Sky Blue | `#56B4E9` |
| Baseline / Text | Neutral Gray / Black | `#6B7280` / `#111827` |

## Typography & Sizing (IEEE / NeurIPS Conventions)
- **Single-column figure width:** `3.5 in` (or `5.5–6.5 in` for reports/READMEs).
- **Double-column figure width:** `7.0 in`.
- **Fonts:** Title `11–12 pt` bold, Axis labels `10 pt`, Tick labels `9 pt`, Annotations `8.5–9 pt`.
- **Spines:** `axes.spines.top = False`, `axes.spines.right = False`, axis line width `0.8 pt`.
- **Grid:** Horizontal or subtle dashed background grid only (`alpha=0.25`, `axes.axisbelow = True`).
- **Export:** Prefer `.svg` for vector crispness, or `.png` with `dpi >= 200` and `bbox_inches="tight"`.
