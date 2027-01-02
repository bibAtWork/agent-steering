#!/usr/bin/env python3
"""Architecture documentation in arc42 form, with diagrams as code (check FF-MNT-ARCH-DOCS).

  arc42.py generate               fills the generated parts of docs/architecture/arc42.md
  arc42.py check [--result FILE]  fails unless the document is complete and current

Generated parts sit between "<!-- arc42:generated NAME -->" or "<!-- arc42:diagram PATH -->" and
"<!-- arc42:end -->": quality goals and requirements from quality/attributes.yaml, the decision index from
docs/adr/, and each diagram's source (PlantUML .puml or Mermaid .mmd, relative to docs/architecture/).
The rules are deliberately high level: the document must exist and stay true, but an ordinary commit does
not have to touch it. The check fails only on:
  - a missing document or a missing arc42 section heading;
  - a diagram that is not code: a referenced or embedded source that is missing or invalid, a diagram in
    docs/architecture/diagrams/ that is not in the document, a diagram-tool file (draw.io, Visio,
    Excalidraw...), or an image in docs/ without the PlantUML/Mermaid source it was rendered from;
  - a top-level building block of the code (scripts/lang/building_blocks.py, if the language has one) that
    is in no diagram: a new one is an architecture change, so the design is updated before the code.
It reports, without failing: empty sections, "TODO(arc42)" lines and out-of-date generated parts
(scripts/verify.sh runs generate first, so they are refreshed without anyone editing the document).
"""
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True  # no __pycache__ in developer-only folders (integrity.py reports any)
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts", "quality"))
import catalogue  # noqa: E402  (same loaders and placeholders as verify)

DOC = "docs/architecture/arc42.md"
DOC_DIR = os.path.dirname(DOC)
DIAGRAM_DIR = "docs/architecture/diagrams"
ADR_DIR = "docs/adr"
BUILDING_BLOCKS = "scripts/lang/building_blocks.py"
SECTIONS = ("Introduction and Goals", "Architecture Constraints", "Context and Scope", "Solution Strategy",
            "Building Block View", "Runtime View", "Deployment View", "Cross-cutting Concepts",
            "Architecture Decisions", "Quality Requirements", "Risks and Technical Debts", "Glossary")
SOURCES = {".puml": "plantuml", ".plantuml": "plantuml", ".pu": "plantuml", ".mmd": "mermaid",
           ".mermaid": "mermaid"}
IMAGES = {".png", ".svg", ".jpg", ".jpeg", ".gif", ".webp"}
TOOL_FILES = (".drawio", ".dio", ".drawio.png", ".drawio.svg", ".vsdx", ".vsd", ".excalidraw", ".graffle",
              ".gliffy")
SKIP_DIRS = {".git", "build", "target", "node_modules", ".gradle", ".idea", ".venv"}
MERMAID_TYPES = {"flowchart", "graph", "sequenceDiagram", "classDiagram", "classDiagram-v2", "stateDiagram",
                 "stateDiagram-v2", "erDiagram", "journey", "gantt", "pie", "quadrantChart", "requirementDiagram",
                 "gitGraph", "C4Context", "C4Container", "C4Component", "C4Dynamic", "C4Deployment", "mindmap",
                 "timeline", "zenuml", "sankey-beta", "xychart-beta", "block-beta", "packet-beta", "kanban",
                 "architecture-beta", "radar-beta", "treemap-beta"}
BLOCK = re.compile(r"(<!-- arc42:(generated|diagram) (\S+) -->\n)(.*?)(<!-- arc42:end -->)", re.S)
SECTION = re.compile(r"^## (\d+)\. (.+?)\s*$", re.M)
TODO = "TODO(arc42)"


def path(relative):
    return os.path.join(ROOT, relative)


def read(relative):
    with open(path(relative), encoding="utf-8") as handle:
        return handle.read()


def cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


# ---------------------------------------------------------------- generated parts

def by_priority():
    return sorted(catalogue.attributes(catalogue.load_catalogue()), key=lambda a: a.get("priority", 99))


def quality_goals():
    rows = ["| Priority | Quality attribute (ISO/IEC 25010) | Goal |", "|---|---|---|"]
    for attribute in by_priority()[:3]:
        goals = "; ".join(cell(s.get("title", s.get("id"))) for s in attribute.get("scenarios") or [])
        rows.append(f"| {attribute.get('priority')} | {cell(attribute.get('name'))} | {goals} |")
    return "\n".join(rows) + "\n"


def production(scenario):
    """How a scenario is watched where it runs: its metrics, why not, or nothing to watch."""
    if scenario.get("monitored_by"):
        return ", ".join(scenario["monitored_by"])
    return f"not monitored: {scenario['not_monitored']}" if scenario.get("not_monitored") else "-"


def quality_requirements():
    thresholds = catalogue.load_thresholds()
    resolve = lambda text: catalogue.PLACEHOLDER.sub(lambda m: thresholds.get(m.group(1), m.group(0)), str(text))
    parts = []
    for attribute in by_priority():
        parts += [f"### {attribute.get('priority')}. {attribute.get('name')}", "",
                  "| ID | Scenario | ISO/IEC 25010:2023 | Stimulus | Response | Response measure | Verified by | In production |",
                  "|---|---|---|---|---|---|---|---|"]
        for scenario in attribute.get("scenarios") or []:
            checks = list(scenario.get("fitness_functions") or [])
            if scenario.get("gherkin"):
                checks.append(f"Gherkin @{scenario.get('id')}")
            characteristics = cell(", ".join(scenario.get("characteristics") or []))
            parts.append(f"| {cell(scenario.get('id'))} | {cell(scenario.get('title', ''))} | {characteristics} | "
                         f"{cell(scenario.get('source', ''))} {cell(scenario.get('stimulus', ''))} | "
                         f"{cell(scenario.get('response', ''))} | {cell(resolve(scenario.get('response_measure')))} | "
                         f"{', '.join(checks)} | {cell(production(scenario))} |")
        parts.append("")
        tradeoffs = [f"- {cell(scenario.get('id'))}: favours {cell(entry['favours'])} over {cell(entry['over'])}: "
                     f"{cell(entry['because'])}"
                     for scenario in attribute.get("scenarios") or [] for entry in scenario.get("tradeoffs") or []]
        if tradeoffs:
            parts += ["Trade-offs:", "", *tradeoffs, ""]
    return "\n".join(parts).rstrip("\n") + "\n"


def decisions():
    folder = path(ADR_DIR)
    files = sorted(f for f in os.listdir(folder) if f.endswith(".md")) if os.path.isdir(folder) else []
    if not files:
        return f"_No decisions recorded yet: add them to `{ADR_DIR}/`._\n"
    lines = []
    for name in files:
        title = name[:-3]
        for line in read(os.path.join(ADR_DIR, name)).splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
                break
        lines.append(f"- [{title}]({os.path.relpath(os.path.join(ADR_DIR, name), DOC_DIR)})")
    return "\n".join(lines) + "\n"


def diagram(relative):
    source = os.path.normpath(os.path.join(DOC_DIR, relative))
    language = SOURCES.get(os.path.splitext(source)[1].lower())
    if language is None or not os.path.isfile(path(source)):
        return f"_Diagram source missing: `{source}`._\n"
    return f"```{language}\n{read(source).rstrip()}\n```\n"


GENERATORS = {"quality-goals": quality_goals, "quality-requirements": quality_requirements, "decisions": decisions}


def render(text):
    def replace(match):
        opening, kind, name, _, end = match.groups()
        if kind == "diagram":
            body = diagram(name)
        elif name in GENERATORS:
            body = GENERATORS[name]()
        else:
            body = f"_Unknown generated part `{name}`._\n"
        return opening + body + end
    return BLOCK.sub(replace, text)


# ---------------------------------------------------------------- checks

def check_sections(text, problems, warnings):
    found = {int(number): (title, match.end()) for match in SECTION.finditer(text)
             for number, title in [match.groups()]}
    headings = list(SECTION.finditer(text))
    for number, title in enumerate(SECTIONS, 1):
        if found.get(number, ("",))[0] != title:
            problems.append(f"{DOC}: section '## {number}. {title}' is missing")
            continue
        index = next(i for i, m in enumerate(headings) if int(m.group(1)) == number)
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        body = [line for line in text[headings[index].end():end].splitlines()
                if line.strip() and not line.lstrip().startswith("#")]
        if not body:
            warnings.append(f"{DOC}: section '{number}. {title}' is empty")
    todo = text.count(TODO)
    if todo:
        warnings.append(f"{DOC}: {todo} {TODO} line(s) still to write")


def check_current(text, warnings):
    expected = render(text)
    if expected != text:
        stale = [m.group(3) for m, e in zip(BLOCK.finditer(text), BLOCK.finditer(expected)) if m.group(0) != e.group(0)]
        warnings.append(f"{DOC}: generated parts are out of date ({', '.join(stale) or 'structure'}); run "
                        "python3 scripts/architecture/arc42.py generate")


def mermaid_problem(text):
    lines, in_front_matter = [], False
    for number, line in enumerate(text.splitlines()):
        stripped = line.strip()
        if number == 0 and stripped == "---":
            in_front_matter = True
            continue
        if in_front_matter:
            in_front_matter = stripped != "---"
            continue
        if stripped and not stripped.startswith("%%"):
            lines.append(stripped)
    if not lines:
        return "is empty"
    keyword = re.split(r"[\s;:]", lines[0], maxsplit=1)[0]
    return None if keyword in MERMAID_TYPES else f"does not start with a Mermaid diagram type (found '{keyword}')"


def plantuml_problem(text):
    open_type = None
    seen = False
    for line in text.splitlines():
        stripped = line.strip()
        start = re.match(r"@start(\w+)", stripped)
        end = re.match(r"@end(\w+)", stripped)
        if start:
            if open_type:
                return f"has @start{start.group(1)} before @end{open_type}"
            open_type, seen = start.group(1), True
        elif end:
            if end.group(1) != open_type:
                return f"has @end{end.group(1)} without @start{end.group(1)}"
            open_type = None
    if not seen:
        return "has no @startuml"
    return f"has no @end{open_type}" if open_type else None


def check_diagrams(text, problems, warnings):
    referenced = set()
    for match in BLOCK.finditer(text):
        if match.group(2) != "diagram":
            continue
        source = os.path.normpath(os.path.join(DOC_DIR, match.group(3)))
        referenced.add(source)
        if SOURCES.get(os.path.splitext(source)[1].lower()) is None:
            problems.append(f"{source}: not a diagram source; use PlantUML (.puml) or Mermaid (.mmd)")
        elif not os.path.isfile(path(source)):
            problems.append(f"{source}: referenced in {DOC} but missing")
    folder = path(DIAGRAM_DIR)
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        source = os.path.join(DIAGRAM_DIR, name)
        if os.path.splitext(name)[1].lower() in SOURCES and source not in referenced:
            problems.append(f"{source}: not in {DOC}; embed it with <!-- arc42:diagram diagrams/{name} -->")
    for source in sorted(referenced | set(diagram_sources())):
        language = SOURCES.get(os.path.splitext(source)[1].lower())
        if not language or not os.path.isfile(path(source)):
            continue
        content = read(source)
        problem = mermaid_problem(content) if language == "mermaid" else plantuml_problem(content)
        if problem:
            problems.append(f"{source}: {problem} ({'Mermaid' if language == 'mermaid' else 'PlantUML'})")
        if TODO in content:
            warnings.append(f"{source}: still a {TODO} template")


def walk():
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            yield os.path.relpath(os.path.join(folder, name), ROOT).replace(os.sep, "/")


def diagram_sources():
    return [f for f in walk() if f.startswith("docs/") and os.path.splitext(f)[1].lower() in SOURCES]


def check_files(problems):
    for file in walk():
        lower = file.lower()
        if lower.endswith(TOOL_FILES):
            problems.append(f"{file}: diagrams are code: use PlantUML or Mermaid, not a diagram tool's file")
        elif lower.startswith("docs/") and os.path.splitext(lower)[1] in IMAGES and "/screenshots/" not in lower:
            stem = os.path.splitext(file)[0]
            if not any(os.path.isfile(path(stem + extension)) for extension in SOURCES):
                problems.append(f"{file}: an image in docs/ needs its diagram source (.puml/.mmd) next to it "
                                "(screenshots go into a screenshots/ folder)")


def check_building_blocks(problems):
    script = path(BUILDING_BLOCKS)
    if not os.path.isfile(script):
        return
    result = subprocess.run([sys.executable, script], capture_output=True, text=True, cwd=ROOT)
    if result.returncode != 0:
        problems.append(f"{BUILDING_BLOCKS} failed: {result.stderr.strip()[:200]}")
        return
    texts = [read(source).lower() for source in diagram_sources()]
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        name, _, where = line.partition(" ")
        word = re.compile(rf"(?<![\w-]){re.escape(name.lower())}(?![\w-])")
        if not any(word.search(text) for text in texts):
            problems.append(f"building block '{name}' ({where.strip() or 'code'}) is in no diagram: update the "
                            f"design in {DIAGRAM_DIR}/ first (skill architecture-as-code)")


def check():
    problems, warnings = [], []
    if not os.path.isfile(path(DOC)):
        problems.append(f"{DOC} is missing: every project keeps its architecture in arc42 form")
    else:
        text = read(DOC)
        check_sections(text, problems, warnings)
        check_current(text, warnings)
        check_diagrams(text, problems, warnings)
    check_files(problems)
    check_building_blocks(problems)
    return problems, warnings


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "generate":
        if not os.path.isfile(path(DOC)):
            print(f"{DOC} is missing", file=sys.stderr)
            return 1
        text = read(DOC)
        updated = render(text)
        if updated != text:
            with open(path(DOC), "w", encoding="utf-8") as handle:
                handle.write(updated)
            print(f"{DOC}: generated parts updated")
        return 0
    if command != "check":
        print(__doc__, file=sys.stderr)
        return 2
    problems, warnings = check()
    for line in problems:
        print(f"FAIL {line}")
    for line in warnings:
        print(f"NOTE {line}")
    if "--result" in sys.argv:
        result = sys.argv[sys.argv.index("--result") + 1]
        os.makedirs(os.path.dirname(path(result)), exist_ok=True)
        with open(path(result), "w", encoding="utf-8") as handle:
            detail = f"{len(problems)} problem(s): {problems[0]}" if problems else (
                f"{len(warnings)} note(s): {warnings[0]}" if warnings else "complete and current")
            handle.write(("fail " if problems else "pass ") + detail + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
