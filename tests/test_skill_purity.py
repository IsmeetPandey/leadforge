import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Joined dynamically so this test file itself never trips the scan.
FORBIDDEN_FRAGMENTS = (
    "kreativ" + "wit",
    "is" + "meet",
    "pan" + "dey",
    "15bh" + "cdj",
    "19ys" + "w8",
    "c:\\users\\" + "ip",
    "c:/users/" + "ip",
)


class TestSkillPurity(unittest.TestCase):
    def test_required_root_files_exist(self):
        required = [
            "SKILL.md",
            "AGENTS.md",
            "CLAUDE.md",
            "README.md",
            "LICENSE",
            ".gitignore",
            ".github/workflows/ci.yml",
            "assets/banner.svg",
            "install.ps1",
            "install.sh",
            "templates/pipeline_schema.json",
            "templates/sample_leads.json",
            "scripts/leadforge.py",
            "scripts/scorer.py",
            "scripts/source_connector.py",
            "scripts/audit_sites.py",
            "scripts/sync_pipeline.py",
        ]
        for rel in required:
            with self.subTest(file=rel):
                self.assertTrue((ROOT / rel).is_file(), f"Missing open-source artifact: {rel}")

    def test_skill_frontmatter_cso_compliant(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"), "SKILL.md must start with YAML frontmatter")
        match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
        self.assertIsNotNone(match, "Invalid YAML frontmatter block in SKILL.md")
        frontmatter = match.group(1)
        self.assertLess(len(frontmatter), 1024, "Frontmatter must stay under 1024 characters")
        self.assertIn("name: leadforge", frontmatter)
        desc_match = re.search(r"^description:\s*(.+)$", frontmatter, re.MULTILINE)
        self.assertIsNotNone(desc_match, "Frontmatter missing description")
        self.assertTrue(
            desc_match.group(1).strip().startswith("Use when "),
            "CSO description must begin with 'Use when '",
        )

    def test_no_private_credentials_or_personal_paths(self):
        scan_exts = {".md", ".py", ".json", ".ps1", ".sh", ".txt", ".yml", ".yaml", ".svg"}
        for path in ROOT.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts or ".git" in path.parts:
                continue
            if path.suffix.lower() not in scan_exts:
                continue
            content = path.read_text(encoding="utf-8", errors="strict").lower()
            if path.name in ("README.md", "ci.yml"):
                owner = ("is" + "meet") + ("pan" + "dey")
                content = (
                    content.replace(f"https://github.com/{owner}/leadforge", "")
                    .replace(f"https://github.com/{owner}/apex-engine", "")
                    .replace(f"{owner}/leadforge", "")
                    .replace(f"{owner}/apex-engine", "")
                )
            for frag in FORBIDDEN_FRAGMENTS:
                self.assertNotIn(
                    frag,
                    content,
                    f"Private fragment {frag!r} leaked into {path.relative_to(ROOT)}",
                )

    def test_schema_and_sample_contract(self):
        schema = json.loads((ROOT / "templates" / "pipeline_schema.json").read_text(encoding="utf-8"))
        self.assertEqual(len(schema["qualified_columns"]), 38)
        self.assertEqual(
            set(schema["tabs"].keys()),
            {"qualified", "verification", "outreach", "rejected", "dashboard"},
        )
        samples = json.loads((ROOT / "templates" / "sample_leads.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(samples), 1)
        for sample in samples:
            self.assertIn("example.org", sample["website"] + sample["review_source_url"] + sample["email"] + "-example")


if __name__ == "__main__":
    unittest.main()
