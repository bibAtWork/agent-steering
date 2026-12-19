"""arc42 architecture documentation and diagrams as code (scripts/architecture/arc42.py, FF-MNT-ARCH-DOCS)."""
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_guard import InstalledRepo, run  # noqa: E402

DOC = "docs/architecture/arc42.md"
DIAGRAMS = "docs/architecture/diagrams"


class Arc42Test(InstalledRepo):
    def setUp(self):
        self.saved = {}
        for name in (DOC, "quality/attributes.yaml", "build.gradle"):
            file = self.repo / name
            self.saved[name] = file.read_text() if file.exists() else None
        self.diagrams = {p.name: p.read_text() for p in (self.repo / DIAGRAMS).iterdir()}

    def tearDown(self):
        for name, text in self.saved.items():
            file = self.repo / name
            if text is None:
                file.unlink(missing_ok=True)
            else:
                file.write_text(text)
        shutil.rmtree(self.repo / DIAGRAMS)
        (self.repo / DIAGRAMS).mkdir()
        for name, text in self.diagrams.items():
            (self.repo / DIAGRAMS / name).write_text(text)
        for extra in ("docs/adr", "src", "docs/images", "design.drawio"):
            path = self.repo / extra
            shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)
        (self.repo / "build/verify/results").mkdir(parents=True, exist_ok=True)

    def arc42(self, *args):
        return run([sys.executable, str(self.repo / "scripts/architecture/arc42.py"), *args], cwd=self.repo,
                   check=False)

    def doc(self):
        return (self.repo / DOC).read_text()

    def assertFails(self, *fragments):
        result = self.arc42("check")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        for fragment in fragments:
            self.assertIn(fragment, result.stdout + result.stderr)

    def assertReports(self, *fragments):
        """High-level rule: reported for the author, but no reason to fail the build or change the doc."""
        result = self.assertPasses()
        for fragment in fragments:
            self.assertIn(fragment, result.stdout)

    def assertPasses(self):
        result = self.arc42("check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    # ------------------------------------------------------------ fresh install

    def test_fresh_install_has_a_current_arc42_document(self):
        text = self.doc()
        for number, title in enumerate(("Introduction and Goals", "Architecture Constraints", "Context and Scope",
                                        "Solution Strategy", "Building Block View", "Runtime View",
                                        "Deployment View", "Cross-cutting Concepts", "Architecture Decisions",
                                        "Quality Requirements", "Risks and Technical Debts", "Glossary"), 1):
            self.assertIn(f"## {number}. {title}", text)
        self.assertIn("QA-S1", text, "quality requirements come from quality/attributes.yaml")
        self.assertIn("```mermaid", text, "diagram sources are embedded")
        result = self.assertPasses()
        self.assertIn("TODO", result.stdout, "unfilled sections are reported")
        self.assertEqual(list(self.repo.glob("scripts/**/__pycache__")), [], "no bytecode in developer-only folders")

    def test_result_file_for_the_quality_summary(self):
        result = self.arc42("check", "--result", "build/verify/results/FF-MNT-ARCH-DOCS")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue((self.repo / "build/verify/results/FF-MNT-ARCH-DOCS").read_text().startswith("pass"))

    # ------------------------------------------------------------ structure

    def test_missing_section_fails(self):
        (self.repo / DOC).write_text(self.doc().replace("## 7. Deployment View", "## 7. Deployment"))
        self.assertFails("7. Deployment View")

    def test_empty_section_is_reported_not_failed(self):
        text = self.doc()
        start = text.index("## 11. Risks and Technical Debts")
        end = text.index("## 12. Glossary")
        (self.repo / DOC).write_text(text[:start] + "## 11. Risks and Technical Debts\n\n" + text[end:])
        self.assertReports("11. Risks and Technical Debts", "empty")

    def test_missing_document_fails(self):
        (self.repo / DOC).unlink()
        self.assertFails(DOC)

    # ------------------------------------------------------------ generated parts: refreshed, never a failure

    def test_catalogue_change_is_reported_and_picked_up_by_generate(self):
        catalogue = self.repo / "quality/attributes.yaml"
        catalogue.write_text(catalogue.read_text().replace("No secrets in the repository",
                                                           "No credentials in the repository"))
        self.assertReports("out of date", "generate")
        self.assertEqual(self.arc42("generate").returncode, 0)
        self.assertIn("No credentials in the repository", self.doc())
        self.assertNotIn("out of date", self.assertPasses().stdout)

    def test_hand_edited_generated_part_is_restored_by_generate(self):
        (self.repo / DOC).write_text(self.doc().replace("QA-S1", "QA-S1 (waived)", 1))
        self.assertReports("out of date")
        self.arc42("generate")
        self.assertNotIn("(waived)", self.doc())

    def test_decisions_index_lists_the_adrs(self):
        adr = self.repo / "docs/adr/0001-use-postgres.md"
        adr.parent.mkdir(parents=True)
        adr.write_text("# 1. Use PostgreSQL for orders\n\nStatus: accepted\n")
        self.assertReports("out of date")
        self.arc42("generate")
        self.assertIn("[1. Use PostgreSQL for orders](../adr/0001-use-postgres.md)", self.doc())
        self.assertPasses()

    def test_diagram_source_change_is_embedded_by_generate(self):
        context = self.repo / DIAGRAMS / "context.mmd"
        context.write_text(context.read_text() + "  system --> bank[Bank]\n")
        self.assertReports("out of date")
        self.arc42("generate")
        self.assertIn("bank[Bank]", self.doc())
        self.assertPasses()

    # ------------------------------------------------------------ diagrams as code

    def test_referenced_diagram_must_exist(self):
        (self.repo / DIAGRAMS / "context.mmd").unlink()
        self.assertFails("context.mmd")

    def test_every_diagram_is_part_of_the_document(self):
        (self.repo / DIAGRAMS / "orphan.puml").write_text("@startuml\nA -> B\n@enduml\n")
        self.assertFails("orphan.puml", "not in")

    def test_invalid_mermaid_fails(self):
        (self.repo / DIAGRAMS / "context.mmd").write_text("users and systems\n")
        self.arc42("generate")
        self.assertFails("context.mmd", "Mermaid")

    def test_plantuml_needs_start_and_end(self):
        self.add_plantuml("runtime.puml", "@startuml\nAlice -> Bob: hello\n")
        self.assertFails("runtime.puml", "@enduml")
        self.add_plantuml("runtime.puml", "@startuml\nAlice -> Bob: hello\n@enduml\n")
        self.assertPasses()

    def add_plantuml(self, name, text):
        (self.repo / DIAGRAMS / name).write_text(text)
        doc = self.doc()
        if f"arc42:diagram diagrams/{name}" not in doc:
            doc = doc.replace("## 6. Runtime View\n", f"## 6. Runtime View\n\n<!-- arc42:diagram diagrams/{name} -->\n"
                                                       "<!-- arc42:end -->\n", 1)
            (self.repo / DOC).write_text(doc)
        self.arc42("generate")

    def test_diagram_tools_files_are_not_diagrams_as_code(self):
        (self.repo / "design.drawio").write_text("<mxfile/>")
        self.assertFails("design.drawio", "PlantUML or Mermaid")

    def test_images_need_their_diagram_source(self):
        images = self.repo / "docs/images"
        images.mkdir(parents=True)
        (images / "overview.png").write_bytes(b"\x89PNG")
        self.assertFails("overview.png", "source")
        (images / "overview.puml").write_text("@startuml\nA -> B\n@enduml\n")
        self.assertPasses()

    # ------------------------------------------------------------ design before code

    def test_every_building_block_appears_in_a_diagram(self):
        (self.repo / "build.gradle").write_text("group = 'com.acme.shop'\n")
        source = self.repo / "src/main/java/com/acme/shop/billing/Invoice.java"
        source.parent.mkdir(parents=True)
        source.write_text("package com.acme.shop.billing;\n\nclass Invoice {}\n")
        self.assertFails("billing", "diagram")
        blocks = self.repo / DIAGRAMS / "building-blocks.puml"
        blocks.write_text(blocks.read_text().replace("@enduml", "[billing] <<com.acme.shop.billing..>>\n@enduml"))
        self.arc42("generate")
        self.assertPasses()


class Arc42VerifyTest(InstalledRepo):
    def test_registered_check_serves_a_quality_scenario(self):
        result = run([sys.executable, str(self.repo / "scripts/quality/catalogue.py"), "check"], cwd=self.repo,
                     check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("FF-MNT-ARCH-DOCS", (self.repo / "scripts/checks.txt").read_text())
        self.assertIn("FF-MNT-ARCH-DOCS", (self.repo / "quality/attributes.yaml").read_text())
        verify = (self.repo / "scripts/verify.sh").read_text()
        self.assertIn("scripts/architecture/arc42.py check", verify)
        self.assertLess(verify.index("scripts/architecture/arc42.py generate"),
                        verify.index("scripts/architecture/arc42.py check"),
                        "verify refreshes the generated parts, so they are never a reason to fail")

    def test_java_building_block_diagram_is_enforced_by_archunit(self):
        diagram = (self.repo / DIAGRAMS / "building-blocks.puml").read_text()
        self.assertIn("<<com.example..>>", diagram, "every class of the base package is in a component")
        test = (self.repo / "src/test/java/architecture/ArchitectureTest.java").read_text()
        self.assertIn("adhereToPlantUmlDiagram", test)
        self.assertIn("docs/architecture/diagrams/building-blocks.puml", test)

    def test_architecture_docs_are_owned_by_the_architect_and_editable_by_the_agent(self):
        owners = (self.repo / ".github/CODEOWNERS").read_text()
        self.assertIn("/docs/architecture/ @owner", owners)
        self.assertIn("/docs/adr/ @owner", owners)
        self.assertEqual(self.guard("write", {"file_path": str(self.repo / DOC)}, True, "Write"), "allow")
        self.assertEqual(self.guard("write", {"file_path": str(self.repo / DIAGRAMS / "x.puml")}, True, "Write"),
                         "allow")
        self.assertEqual(self.guard("write", {"file_path": str(self.repo / DIAGRAMS / "building-blocks.puml")}, True,
                                    "Write"), "ask", "the Java building-block diagram is an ArchUnit rule")
        self.assertEqual(self.guard("write", {"file_path": str(self.repo / "scripts/architecture/arc42.py")}, True,
                                    "Write"), "block")


if __name__ == "__main__":
    unittest.main()
