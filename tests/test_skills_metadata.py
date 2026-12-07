import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"


class TestSkillsMetadata(unittest.TestCase):
    def test_all_skills_have_valid_frontmatter_and_files(self) -> None:
        skill_dirs = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())
        self.assertGreaterEqual(len(skill_dirs), 4)

        for sdir in skill_dirs:
            skill_md = sdir / "SKILL.md"
            self.assertTrue(skill_md.exists(), f"Missing SKILL.md in {sdir}")
            text = skill_md.read_text(encoding="utf-8")

            match = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, flags=re.DOTALL)
            self.assertIsNotNone(match, f"Missing YAML frontmatter in {skill_md}")
            fm = match.group(1)

            name_match = re.search(r"^name:\s*(\S+)\s*$", fm, flags=re.MULTILINE)
            self.assertIsNotNone(name_match, f"Missing name field in {skill_md}")
            self.assertEqual(name_match.group(1), sdir.name)

            desc_match = re.search(r"^description:\s*(.+)$", fm, flags=re.MULTILINE)
            self.assertIsNotNone(desc_match, f"Missing description in {skill_md}")
            self.assertGreaterEqual(len(desc_match.group(1).strip()), 30)

            for ref_match in re.finditer(r"((?:scripts|references)/[A-Za-z0-9_.\-/]+)", text):
                rel = ref_match.group(1)
                self.assertTrue(
                    (sdir / rel).exists(),
                    f"Referenced path '{rel}' not found in {sdir}",
                )


if __name__ == "__main__":
    unittest.main()
