#!/usr/bin/env python3
"""Runs the Python checks and writes build/verify/results/<check id> and build/verify/gherkin.json.

Every tool gets its configuration from a developer-only or architect-approvable file passed explicitly, so
configuration in pyproject.toml or in other files an agent may edit is not read. Tool versions come from
config/tools/requirements.txt (the mutation tool from config/tools/mutation/), the project's own dependencies from uv.lock.
"""
import configparser
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ElementTree

sys.dont_write_bytecode = True  # no __pycache__ in developer-only folders (integrity.py reports any)

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
LANG = os.path.join(ROOT, "scripts", "lang")
sys.path.insert(0, os.path.join(ROOT, "scripts", "quality"))

RESULTS = os.path.join(ROOT, "build", "verify", "results")
GHERKIN = os.path.join(ROOT, "build", "verify", "gherkin.json")
TEST_RESULTS = os.path.join(ROOT, "build", "test-results")
TOOL_CHECKS = ("FF-SEC-INSTALL", "FF-MNT-FORMAT", "FF-MNT-STYLE", "FF-REL-NULLNESS", "FF-SEC-SAST", "FF-MNT-ARCHITECTURE",
               "FF-FUN-TESTS", "FF-FUN-ACCEPTANCE", "FF-MNT-COVERAGE", "FF-MNT-MUTATION")
# Folders that hold no project code. Everything else that is Python must be where the gates look.
NOT_PROJECT_CODE = {".git", "build", ".venv", "scripts", ".claude", ".kiro", ".aidlc-plugins", "aidlc"}
IMPORT_CONTRACTS = "tests/architecture/importlinter.ini"


def record(check, text):
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, check), "w", encoding="utf-8") as handle:
        handle.write(text + "\n")


def thresholds():
    values = {}
    with open(os.path.join(ROOT, "quality", "thresholds.properties"), encoding="utf-8") as handle:
        for line in handle:
            key, separator, value = line.strip().partition("=")
            if separator and not key.startswith("#"):
                values[key.strip()] = value.strip()
    return values


def root_package(root=ROOT):
    parser = configparser.ConfigParser()
    parser.read(os.path.join(root, IMPORT_CONTRACTS), encoding="utf-8")
    return parser.get("importlinter", "root_package", fallback="").strip()


def python_files(root):
    found = []
    for folder, dirs, files in os.walk(root):
        relative = os.path.relpath(folder, root)
        if relative == ".":
            dirs[:] = [d for d in dirs if d not in NOT_PROJECT_CODE]
        found += [os.path.normpath(os.path.join(relative, name)).replace(os.sep, "/")
                  for name in files if name.endswith((".py", ".pyi"))]
    return sorted(found)


def misplaced_code(files, package):
    """Python files no gate looks at: outside src/<package>/ and tests/, or stubs that replace types."""
    if not package:
        return [f"{IMPORT_CONTRACTS}: root_package is missing"]
    problems = []
    for file in files:
        if file.endswith(".pyi"):
            problems.append(f"{file}: stub files replace the types of the code they describe")
        elif not (file.startswith(f"src/{package}/") or file.startswith("tests/")):
            problems.append(f"{file}: outside src/{package}/ and tests/, where no check looks")
    return problems


def run(command, env=None, mutation=False):
    """Runs a gate tool inside the locked project environment plus the pinned tools; returns its exit code.

    With mutation, the mutation tool is added. It needs a package built from source, so builds are allowed for
    that one call; the project's own dependencies were installed without builds before.
    """
    wrapped = ["uv", "run", "--quiet", "--locked", "--with-requirements", "config/tools/requirements.txt"]
    if mutation:
        wrapped += ["--with-requirements", "config/tools/mutation/requirements.txt"]
        env = {key: value for key, value in (env or os.environ).items() if key != "UV_NO_BUILD"}
    wrapped.append("--")
    sys.stdout.flush()
    return subprocess.call(wrapped + command, cwd=ROOT, env=env)


def environment():
    # sys.monitoring measures line coverage with almost no overhead (Python 3.12 and later).
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", UV_PYTHON_DOWNLOADS="never", COVERAGE_CORE="sysmon",
               UV_PROJECT_ENVIRONMENT=os.path.join(ROOT, "build", "venv"))
    env["PYTHONPATH"] = os.pathsep.join([os.path.join(ROOT, "src"), LANG])
    # Only ready-built wheels: a source package would run its own code while it is installed.
    if not builds_allowed():
        env["UV_NO_BUILD"] = "1"
    return env


def builds_allowed():
    try:
        return thresholds().get("install.build.scripts") == "allowed"
    except OSError:
        return False


def fail_all(reason):
    print(reason, file=sys.stderr)
    for check in TOOL_CHECKS:
        record(check, f"fail {reason.splitlines()[0]}")
    with open(GHERKIN, "w", encoding="utf-8") as handle:
        json.dump([], handle)


def junit_cases(report):
    if not os.path.exists(report):
        return []
    cases = []
    for case in ElementTree.parse(report).getroot().iter("testcase"):
        failed = case.find("failure") is not None or case.find("error") is not None
        cases.append({"class": case.get("classname", ""), "name": case.get("name", ""), "failed": failed,
                      "skipped": case.find("skipped") is not None})
    return cases


def group_result(cases, empty):
    failed = [f"{c['class']}.{c['name']}" for c in cases if c["failed"]]
    executed = [c for c in cases if not c["skipped"]]
    skipped = len(cases) - len(executed)
    note = f", {skipped} skipped (each skip needs a written reason)" if skipped else ""
    if failed:
        return f"fail {len(failed)} of {len(executed)}: {'; '.join(failed[:5])}{note}"
    if not executed:
        return f"fail {empty}" + (f" ({skipped} skipped)" if skipped else "")
    return f"pass {len(executed)} tests{note}"


def pytest_problem(status, cases):
    """pytest's exit code must agree with its report: a crash must never read as a pass."""
    nothing_collected = status == 5 and not cases  # group_result then says that no tests ran
    if status == 0 or nothing_collected or (status == 1 and any(c["failed"] for c in cases)):
        return None
    return f"fail pytest exited with {status} without a matching test failure (see the output above)"


def acceptance_result(runs, scenarios, cases):
    """runs: what the BDD plugin saw; scenarios: (feature file, scenario name) of every feature file."""
    ran = {(run["uri"], run["name"]) for run in runs}
    missing = [f"{name} ({uri})" for uri, name in scenarios if (uri, name) not in ran]
    bad = [run["name"] for run in runs if run["status"] != "PASSED"]
    broken = [c["name"] for c in cases if c["failed"]]
    if bad:
        return f"fail {len(bad)} of {len(runs)} scenarios: {'; '.join(bad[:5])}"
    if broken:
        return f"fail {'; '.join(broken[:5])}"
    if missing:
        return f"fail {len(missing)} scenarios did not run: {'; '.join(missing[:5])}"
    return f"pass {len(runs)} scenarios"


def feature_scenarios():
    import catalogue  # the harness's own reader, so both agree on what a scenario is

    return [(feature["file"].replace(os.sep, "/"), scenario["name"])
            for feature in catalogue.load_features() for scenario in feature["scenarios"]]


def run_tests(env):
    os.makedirs(TEST_RESULTS, exist_ok=True)
    pytest = ["-m", "pytest", "-c", "config/pytest.ini", "--rootdir=."]
    unit_report = os.path.join(TEST_RESULTS, "unit.xml")
    architecture_report = os.path.join(TEST_RESULTS, "architecture.xml")
    for stale in (unit_report, architecture_report, GHERKIN):
        if os.path.exists(stale):
            os.remove(stale)

    # Production code is measured by the behaviour tests only: architecture tests import it without testing it.
    status = run(["python", "-m", "coverage", "run", "--rcfile=config/coveragerc", *pytest, "tests",
                  "--ignore=tests/architecture", "-p", "bdd_report", f"--junitxml={unit_report}"],
                 dict(env, BDD_REPORT=GHERKIN))
    cases = junit_cases(unit_report)
    acceptance = [c for c in cases if c["class"].startswith("tests.bdd.")]
    tests = [c for c in cases if c not in acceptance]
    problem = pytest_problem(status, cases)
    record("FF-FUN-TESTS", problem or group_result(tests, "no tests ran"))
    try:
        with open(GHERKIN, encoding="utf-8") as handle:
            runs = json.load(handle)
    except (OSError, ValueError):
        runs = None
        with open(GHERKIN, "w", encoding="utf-8") as handle:
            json.dump([], handle)
    if runs is None:
        record("FF-FUN-ACCEPTANCE", "fail no scenario report (runner tests/bdd/test_features.py)")
    else:
        record("FF-FUN-ACCEPTANCE", problem or acceptance_result(runs, feature_scenarios(), acceptance))

    status = run(["python", *pytest, "tests/architecture", f"--junitxml={architecture_report}"], env)
    cases = junit_cases(architecture_report)
    record("FF-MNT-ARCHITECTURE",
           pytest_problem(status, cases) or group_result(cases, "no architecture tests ran"))


def changed_modules(package):
    """Locally, the production files changed since the session base; None means all of them (CI)."""
    def git(*arguments):
        done = subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, text=True)
        return done.stdout if done.returncode == 0 else ""

    if os.environ.get("CI"):
        return None
    base = (os.environ.get("VERIFY_BASE") or git("merge-base", "HEAD", "@{upstream}").strip()
            or git("merge-base", "HEAD", "origin/HEAD").strip())
    if not base:
        return None
    source = f"src/{package}"
    names = git("diff", "--name-only", base, "--", source).split("\n")
    names += git("ls-files", "--others", "--exclude-standard", "--", source).split("\n")
    return sorted({n for n in names if n.endswith(".py") and os.path.isfile(os.path.join(ROOT, n))})


def main():
    shutil.rmtree(os.path.join(ROOT, "build", "coverage"), ignore_errors=True)
    os.makedirs(os.path.dirname(GHERKIN), exist_ok=True)
    env = environment()
    if not shutil.which("uv"):
        fail_all("uv is not installed (see docs/language.md)")
        return 1
    if run(["python", "-c", ""], env) != 0:
        fail_all("the environment cannot be built: is uv.lock up to date (uv lock)? Does a dependency ship only "
                 "source (install.build.scripts)?")
        return 1
    package = root_package()
    problems = misplaced_code(python_files(ROOT), package)
    if problems:
        fail_all("Quality gate weakened:\n - " + "\n - ".join(problems))
        return 1
    if subprocess.call([sys.executable, os.path.join(LANG, "suppressions.py")], cwd=ROOT) != 0:
        fail_all("in-code suppressions without a reason (see above)")
        return 1

    limits = thresholds()
    record("FF-SEC-INSTALL", "skipped builds are allowed (install.build.scripts)" if builds_allowed()
           else "pass no dependency was built while installing")
    targets = [d for d in ("src", "tests") if os.path.isdir(os.path.join(ROOT, d))]
    ruff = ["ruff", "--config", "config/ruff.toml"]
    for check, command, failure in (
            ("FF-MNT-FORMAT", [*ruff, "format", "--check", "--no-cache", "--no-respect-gitignore", *targets],
             "fail ruff format: run ./scripts/lang/format.sh"),
            ("FF-MNT-STYLE", [*ruff, "check", "--no-cache", "--no-respect-gitignore", *targets],
             "fail ruff check"),
            ("FF-REL-NULLNESS", ["mypy", "--config-file", "config/mypy.ini", *targets], "fail mypy (strict)"),
            ("FF-SEC-SAST", ["bandit", "--quiet", "--recursive", "src", "--configfile", "config/bandit.yaml",
                             "--confidence-level", limits["sast.min.confidence"].lower()],
             "fail bandit findings")):
        record(check, "pass" if run(command, env) == 0 else failure)

    run_tests(env)

    minimum = float(limits["coverage.line.minimum"]) * 100
    covered = run(["python", "-m", "coverage", "report", "--rcfile=config/coveragerc", "--show-missing",
                   f"--fail-under={minimum:g}"], env)
    record("FF-MNT-COVERAGE", "pass" if covered == 0 else f"fail line coverage below {minimum:g} %")

    modules = changed_modules(package)
    if limits.get("mutation.run") != "on":
        record("FF-MNT-MUTATION", "skipped mutation testing is off (mutation.run in quality/thresholds.properties)")
    elif modules == []:
        record("FF-MNT-MUTATION", "pass no production file changed since the session base (CI mutates all)")
    else:
        mutation = run(["python", "scripts/lang/mutation.py", limits["mutation.score.minimum"],
                        limits["mutation.timeout.seconds"], *(modules or [f"src/{package}"])], env, mutation=True)
        scope = "" if modules is None else " (changed files only; CI mutates every file)"
        record("FF-MNT-MUTATION",
               ("pass" if mutation == 0 else "fail see the mutation output above") + scope)

    failed = []
    for check in TOOL_CHECKS:
        with open(os.path.join(RESULTS, check), encoding="utf-8") as handle:
            if handle.read().startswith("fail"):
                failed.append(check)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
