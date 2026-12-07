import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "anti-matplotlib-slop" / "scripts"))

import pub_style  # noqa: E402


class TestAntiMatplotlibSlop(unittest.TestCase):
    def test_lint_catches_slop_patterns(self) -> None:
        sloppy = """
import matplotlib.pyplot as plt
plt.pie([40, 60], labels=["A", "B"])
plt.imshow(data, cmap="jet")
plt.savefig("out.png", dpi=72)
plt.show()
"""
        issues = pub_style.lint_plot_script(sloppy, "sloppy.py")
        rules = {i["rule_id"] for i in issues}
        self.assertIn("PLT001", rules)
        self.assertIn("PLT002", rules)
        self.assertIn("PLT003", rules)
        self.assertIn("PLT004", rules)

    def test_lint_passes_clean_script(self) -> None:
        clean = """
import matplotlib.pyplot as plt
fig, ax = plt.subplots()
ax.barh(["Baseline", "Model"], [0.71, 0.91], color="#0072B2")
ax.set_xlabel("Macro-F1 Score")
ax.set_ylabel("Method")
fig.savefig("results.png", dpi=300, bbox_inches="tight")
"""
        issues = pub_style.lint_plot_script(clean, "clean.py")
        self.assertEqual(issues, [])

    def test_csv_to_booktabs_latex_escaping_and_bold(self) -> None:
        csv_data = (
            "Model_Name,Macro_F1,Latency_ms\n"
            "Baseline_A,0.750,12.4\n"
            "Proposed_Model,0.914,8.2\n"
        )
        tex = pub_style.csv_to_booktabs_latex(
            csv_data,
            caption="Benchmark Results (100%)",
            label="tab:bench",
            bold_max_cols=["Macro_F1"],
            bold_min_cols=["Latency_ms"],
        )
        self.assertIn(r"\toprule", tex)
        self.assertIn(r"\midrule", tex)
        self.assertIn(r"\bottomrule", tex)
        self.assertIn(r"Proposed\_Model", tex)
        self.assertIn(r"\textbf{0.914}", tex)
        self.assertIn(r"\textbf{8.2}", tex)
        self.assertIn(r"100\%", tex)


if __name__ == "__main__":
    unittest.main()
