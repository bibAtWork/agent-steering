"""verify.sh's first consistency rule: .claude and .kiro hold the same skills, apart from AI-DLC's own.

Run: python3 -m unittest discover -s tests
"""
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_guard import InstalledRepo, run  # noqa: E402

DIFFER = "skills differ between .claude and .kiro"
PASSED = "the check after the skill comparison ran"


class SkillSyncTest(InstalledRepo):
    def setUp(self):
        for harness in (".claude", ".kiro"):
            self.addCleanup(self.restore, self.repo / harness / "skills", self.tmp / f"saved{harness}")
            shutil.copytree(self.repo / harness / "skills", self.tmp / f"saved{harness}")
        # Stop verify.sh right after the skill comparison: the rest of the gate needs the whole toolchain.
        (self.repo / "scripts/quality/catalogue.py").write_text(f"raise SystemExit({PASSED!r})\n")

    @staticmethod
    def restore(skills, saved):
        shutil.rmtree(skills)
        saved.rename(skills)

    def add(self, relative):
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("a skill\n")

    def verify(self):
        return run(["bash", "scripts/verify.sh"], cwd=self.repo, check=False).stderr

    def assertInSync(self):
        stderr = self.verify()
        self.assertNotIn(DIFFER, stderr)
        self.assertIn(PASSED, stderr)

    def test_installed_skills_are_in_sync(self):
        self.assertInSync()

    def test_aidlc_skills_in_one_harness_only_are_ignored(self):
        for harness in (".claude", ".kiro"):  # `aidlc config --harness` fills only the harness it names
            with self.subTest(harness=harness):
                self.add(f"{harness}/skills/aidlc/SKILL.md")
                self.add(f"{harness}/skills/aidlc-code-generation/SKILL.md")
                self.assertInSync()
                shutil.rmtree(self.repo / harness / "skills/aidlc")
                shutil.rmtree(self.repo / harness / "skills/aidlc-code-generation")

    def test_differences_between_the_other_skills_still_fail(self):
        self.add(".claude/skills/aidlc/SKILL.md")  # as in a project with AI-DLC
        for relative in (".claude/skills/bdd-tdd/SKILL.md", ".kiro/skills/bdd-tdd/SKILL.md",
                         ".claude/skills/only-claude/SKILL.md", ".kiro/skills/only-kiro/SKILL.md"):
            with self.subTest(relative=relative):
                path = self.repo / relative
                before = path.read_text() if path.exists() else None
                self.add(relative)
                self.assertIn(DIFFER, self.verify())
                if before is None:
                    shutil.rmtree(path.parent)
                else:
                    path.write_text(before)


if __name__ == "__main__":
    unittest.main()
