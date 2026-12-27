"""The Python template's import rules, each broken on purpose: a rule only seen passing is not shown to work.

Needs import-linter; skipped without it (run it with the template's config/tools/requirements.txt).
"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

INI = Path(__file__).resolve().parents[1] / "templates" / "python" / "tests" / "architecture" / "importlinter.ini"
try:
    import importlinter  # noqa: F401
except ImportError:
    importlinter = None

MODULES = {
    "alpha/domain/model.py": "",
    "alpha/application/use.py": "from example.alpha.domain import model\n",
    "alpha/adapters/db.py": "from example.alpha.application import use\nfrom example.beta import public\n",
    "alpha/public.py": "from example.alpha.application import use\n",
    "beta/domain/model.py": "",
    "beta/application/use.py": "from example.beta.domain import model\n",
    "beta/adapters/db.py": "from example.beta.application import use\n",
    "beta/public.py": "from example.beta.application import use\n",
    "web/pages.py": "from example.alpha import public\n",
    "app/wiring.py": "from example.alpha.adapters import db\nfrom example.web import pages\n",
    "__main__.py": "from example.app import wiring\n",
}
ONE_MODULE = {
    "domain/model.py": "",
    "application/use.py": "from example.domain import model\n",
    "adapters/db.py": "from example.application import use\nfrom example.domain import model\n",
}


def holds(files):
    """True if the template's contracts hold for a project made of these files."""
    root = Path(tempfile.mkdtemp())
    try:
        for name, text in files.items():
            path = root / "example" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        for folder in [root / "example", *(p for p in (root / "example").rglob("*") if p.is_dir())]:
            (folder / "__init__.py").touch()
        shutil.copy(INI, root / "importlinter.ini")
        code = ("import sys; sys.path.insert(0, '.'); from importlinter.cli import lint_imports; "
                "raise SystemExit(lint_imports(config_filename='importlinter.ini', no_cache=True))")
        done = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, check=False)
        return done.returncode == 0
    finally:
        shutil.rmtree(root)


def with_line(base, name, line):
    files = dict(base)
    files[name] = files.get(name, "") + line
    return files


@unittest.skipIf(importlinter is None, "import-linter is not installed")
class ModuleRules(unittest.TestCase):
    def test_both_allowed_layouts_hold(self):
        self.assertTrue(holds(MODULES))
        self.assertTrue(holds(ONE_MODULE))

    def test_each_broken_rule_is_found(self):
        cases = {
            "a domain uses its own adapters": ("alpha/domain/model.py", "from example.alpha.adapters import db\n"),
            "another module's domain": ("alpha/adapters/db.py", "from example.beta.domain import model\n"),
            "a domain uses another module": ("alpha/domain/model.py", "from example.beta import public\n"),
            "web reaches into a module": ("web/pages.py", "from example.alpha.application import use\n"),
            "a module imports web": ("alpha/application/use.py", "from example.web import pages\n"),
        }
        for label, (name, line) in cases.items():
            with self.subTest(label):
                self.assertFalse(holds(with_line(MODULES, name, line)))

    def test_a_module_added_later_is_covered_without_a_new_line(self):
        added = {**MODULES, "gamma/domain/model.py": "", "gamma/application/use.py": "", "gamma/adapters/db.py": ""}
        self.assertTrue(holds(added))
        self.assertFalse(holds(with_line(added, "gamma/application/use.py", "from example.beta.adapters import db\n")))
        self.assertFalse(holds(with_line(added, "gamma/domain/model.py", "from example.gamma.adapters import db\n")))

    def test_the_layers_hold_in_a_project_of_one_module(self):
        for name, line in (("domain/model.py", "from example.application import use\n"),
                           ("application/use.py", "from example.adapters import db\n")):
            with self.subTest(name):
                self.assertFalse(holds(with_line(ONE_MODULE, name, line)))


if __name__ == "__main__":
    unittest.main()
