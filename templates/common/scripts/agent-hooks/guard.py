#!/usr/bin/env python3
"""PreToolUse guard for Claude Code and Kiro: keeps agents out of guardrail files.

Usage: guard.py write|shell [--can-ask] < hook-payload.json
  exit 2            block; stderr goes to the agent
  exit 0, no output allow
  exit 0, JSON      only with --can-ask (Claude Code): permissionDecision "ask" for files an
                    architect may approve in the session (architecture rules, catalogue, thresholds)
Kiro has no "ask" decision for PreToolUse hooks, so there the same files are blocked.
Approved Gherkin features are "ask" too; an agent may only add new feature files tagged @proposed
at feature level, and edit those without removing the tag.

Paths are matched from the project root, case-insensitively (macOS and Windows file systems).
Best effort only: a shell can always be tricked (a script file, a variable, an unknown tool).
CI, CODEOWNERS and branch protection are the real gate.

Owner decision: where a command's targets are unclear the guard blocks (safer): inline interpreter code
that names a guardrail path (even to read it), patches whose targets it cannot read, find -delete /
-exec or git checkout/restore on a folder containing guardrail files (e.g. "."), and xargs feeding a
writing command.
"""
import fnmatch
import glob
import json
import os
import re
import shlex
import sys

from hook_input import ROOT, absolute, paths_in, read_event, working_dir

BLOCK, ASK, FEATURE = "block", "ask", "feature"
SEVERITY = {None: 0, FEATURE: 1, ASK: 1, BLOCK: 2}
LANGUAGE_RULES = os.path.join(ROOT, "scripts", "lang", "protected.txt")
# Project-relative paths. A trailing "/" covers the whole folder.
COMMON_RULES = [(BLOCK, path) for path in (
    "AGENTS.md", "CLAUDE.md", ".claude/", ".kiro/hooks/", ".kiro/skills/", ".kiro/steering/",
    ".kiro/settings/", ".kiro/agents/", "scripts/", ".github/", "docs/STEERING.md", "docs/language.md",
)] + [(ASK, "quality/")]
ROOTS = {ROOT, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))}
GLOB_CHARS = re.compile(r"[*?\[]")
PROJECT_VARIABLE = re.compile(r"^(\$\{?(CLAUDE_PROJECT_DIR|KIRO_PROJECT_DIR)\}?)")
PWD_VARIABLE = re.compile(r"^(\$\{?PWD\}?)")
ANY_VARIABLE = re.compile(r"\$\{?\w+\}?|`[^`]*`")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
DIFF_PATH = re.compile(r"^(?:(?:\+\+\+|---) (?:[ab]/)?([^\s]+)|diff --git a/(\S+) b/(\S+))", re.MULTILINE)
SKIP_SECURITY = re.compile(r"\bSKIP_SECURITY\s*=|\bexport\s+SKIP_SECURITY\b")
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
INTERPRETERS = re.compile(r"^(python[0-9.]*|node|nodejs|deno|bun|ruby|perl|php|pwsh|osascript)$")
INLINE_CODE_FLAGS = {"-c", "-e", "-E", "-r", "--eval", "--command", "-Command"}
WRAPPERS = {"sudo", "command", "nohup", "time", "exec", "builtin", "nice", "stdbuf", "env", "timeout", "doas"}
PATCHERS = {"patch"}


class GuardError(Exception):
    pass


FILE_SUFFIX = "Only humans edit guardrail files: ask the user. Do not work around this through the shell."
SKIP_SUFFIX = ("Verification must run in full; only a human may skip it. "
               "Fix the cause, or ask the user. Do not work around this.")


class Finding:
    def __init__(self):
        self.level, self.reason, self.suffix = None, "", FILE_SUFFIX

    def add(self, level, reason, suffix=FILE_SUFFIX):
        level = ASK if level == FEATURE else level
        if SEVERITY[level] > SEVERITY[self.level]:
            self.level, self.reason, self.suffix = level, reason, suffix


# ---------------------------------------------------------------- rules and paths

def load_rules():
    try:
        with open(LANGUAGE_RULES, encoding="utf-8") as listing:
            text = listing.read()
    except OSError as error:
        raise GuardError(f"cannot read scripts/lang/protected.txt ({error.strerror}); "
                         "the language template is incomplete.") from error
    rules = list(COMMON_RULES)
    for number, line in enumerate(text.splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 2 or parts[0] not in (BLOCK, ASK, FEATURE):
            raise GuardError(f"scripts/lang/protected.txt line {number}: expected '<block|ask|feature> <path>'.")
        rules.append((parts[0], parts[1]))
    return [(level, path.casefold()) for level, path in rules]


def relative(path, root):
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    if rel == ".." or rel.startswith("../"):
        return None
    return "" if rel == "." else rel.casefold()


def ancestors(rule):
    parts = rule.rstrip("/").split("/")
    yield from ("/".join(parts[:end]) for end in range(1, len(parts) + 1))
    if rule.endswith("/"):
        yield rule + "x"


def rule_level(rel, rules, contains):
    """Strictest rule covering rel. With contains, also rules for files inside folder rel."""
    worst = None
    for level, rule in rules:
        hit = (rel + "/").startswith(rule) if rule.endswith("/") else rel == rule
        if not hit and contains:
            hit = rel == "" or rule.startswith(rel + "/")
        if not hit and GLOB_CHARS.search(rel):
            hit = any(fnmatch.fnmatchcase(candidate, rel) for candidate in ancestors(rule))
        if hit and SEVERITY[level] > SEVERITY[worst]:
            worst = level
    return worst


def substitute(word, cwd):
    """Replaces shell variables with the best guess of what they point to."""
    match = PROJECT_VARIABLE.match(word)
    if match:
        return ROOT + word[match.end():]
    match = PWD_VARIABLE.match(word)
    if match:
        return cwd + word[match.end():]
    if ANY_VARIABLE.search(word):
        # Unknown prefix: assume the rest is project-relative (safer).
        rest = ANY_VARIABLE.split(word)[-1].lstrip("/")
        return os.path.join(ROOT, rest) if rest else ROOT
    return word


def path_level(word, cwd, rules, contains=False):
    if not word:
        return None
    path = absolute(substitute(word, cwd), cwd)
    targets = {path, os.path.realpath(path)}
    if GLOB_CHARS.search(word):
        targets.update(os.path.normpath(match) for match in glob.glob(path))
    worst = None
    for target in targets:
        for root in ROOTS:
            rel = relative(target, root)
            level = None if rel is None else rule_level(rel, rules, contains)
            if SEVERITY[level] > SEVERITY[worst]:
                worst = level
    return worst


def check_paths(words, cwd, rules, finding, why, contains=False):
    for word in words:
        level = path_level(word, cwd, rules, contains)
        if level:
            finding.add(level, f"{why} {word}")


# ---------------------------------------------------------------- shell parsing

def strip_heredocs(command):
    """Returns the command without heredoc bodies, and the bodies."""
    lines, bodies, kept, pending = command.split("\n"), [], [], []
    body = None
    for line in lines:
        if pending:
            strip_tabs, terminator = pending[0]
            if (line.lstrip("\t") if strip_tabs else line) == terminator:
                bodies.append("\n".join(body))
                pending.pop(0)
                body = []
            else:
                body.append(line)
            continue
        kept.append(line)
        for match in HEREDOC.finditer(line):
            pending.append((match.group(0).startswith("<<-"), match.group(2)))
            body = []
    if pending:
        bodies.append("\n".join(body or []))
    return "\n".join(kept), bodies


def scan(text):
    """Quote-aware pass: unquoted newlines become ';', comments are dropped,
    command substitutions are collected and replaced by a variable."""
    out, subs, quote, i = [], [], None, 0
    while i < len(text):
        char = text[i]
        if quote == "'":
            quote = None if char == "'" else quote
        elif char == "\\" and i + 1 < len(text):
            if text[i + 1] == "\n" and quote is None:
                i += 2
                continue
            out.append(text[i:i + 2])
            i += 2
            continue
        elif char == "$" and text[i + 1:i + 2] == "(":
            end, depth = i + 2, 1
            while end < len(text) and depth:
                depth += {"(": 1, ")": -1}.get(text[end], 0)
                end += 1
            inner = text[i + 2:end - 1]
            subs.append(inner)
            out.append("$PWD" if inner.strip() == "pwd" else "$SUBSTITUTION")
            i = end
            continue
        elif char == "`" and quote != "'":
            end = text.find("`", i + 1)
            end = len(text) if end < 0 else end
            inner = text[i + 1:end]
            subs.append(inner)
            out.append("$PWD" if inner.strip() == "pwd" else "$SUBSTITUTION")
            i = end + 1
            continue
        elif quote == '"':
            quote = None if char == '"' else quote
        elif char in "'\"":
            quote = char
        elif char == "\n":
            char = " ; "
        elif char == "#" and (not out or out[-1][-1:] in " \t;|&("):
            while i < len(text) and text[i] != "\n":
                i += 1
            continue
        out.append(char)
        i += 1
    return "".join(out), subs


def tokenize(text):
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def is_operator(token):
    return bool(token) and all(char in "();<>|&" for char in token)


def segments(tokens):
    current = []
    for token in tokens:
        if (is_operator(token) and "<" not in token and ">" not in token) or token in ("{", "}", "!"):
            if current:
                yield current
            current = []
        else:
            current.append(token)
    if current:
        yield current


def split_redirections(segment):
    words, writes, reads = [], [], []
    i = 0
    while i < len(segment):
        token = segment[i]
        target = segment[i + 1] if i + 1 < len(segment) else ""
        if is_operator(token) and ">" in token:
            if not (token.endswith("&") and (target.isdigit() or target == "-")):
                writes.append(target)
            i += 2
        elif is_operator(token) and "<" in token:
            if token == "<":
                reads.append(target)
            i += 2
        else:
            words.append(token)
            i += 1
    return words, writes, reads


def command_of(words):
    """Skips assignments and wrappers (sudo, env, timeout...). Returns (name, arguments)."""
    i = 0
    while i < len(words):
        word = words[i]
        name = os.path.basename(word)
        if ASSIGNMENT.match(word):
            i += 1
        elif name in WRAPPERS:
            i += 1
            while i < len(words) and (words[i].startswith("-") or (name == "env" and ASSIGNMENT.match(words[i]))):
                i += 1
            if name == "timeout" and i < len(words):
                i += 1
        else:
            return name, words[i + 1:]
    return None, []


def operands(arguments):
    result, only_operands = [], False
    for argument in arguments:
        if only_operands or not argument.startswith("-") or argument == "-":
            result.append(argument)
        elif argument == "--":
            only_operands = True
    return result


def short_flags(arguments):
    return "".join(a[1:] for a in arguments if a.startswith("-") and not a.startswith("--"))


def patch_targets(texts):
    targets = set()
    for text in texts:
        for match in DIFF_PATH.finditer(text):
            targets.update(path for path in match.groups() if path and path != "/dev/null")
    return targets


def read_small(path, cwd):
    try:
        with open(absolute(path, cwd), encoding="utf-8", errors="replace") as handle:
            return handle.read(1_000_000)
    except OSError:
        return None


# ---------------------------------------------------------------- shell rules

class ShellCheck:
    def __init__(self, rules, finding):
        self.rules, self.finding = rules, finding

    def paths(self, words, cwd, why, contains=False):
        check_paths(words, cwd, self.rules, self.finding, why, contains)

    def mentions(self, text, cwd, why):
        """Inline code: any path-like word that names a guardrail file counts as a write."""
        self.paths(set(re.findall(r"[A-Za-z0-9_.\-/~$]+", text)), cwd, why)

    def command(self, command, cwd, depth=0):
        if depth > 5:
            self.finding.add(BLOCK, "command nests too deeply to check.")
            return
        if SKIP_SECURITY.search(command):
            self.finding.add(BLOCK, "SKIP_SECURITY is a human-only opt-out of verification.", SKIP_SUFFIX)
        text, bodies = strip_heredocs(command)
        text, substitutions = scan(text)
        for inner in substitutions:
            self.command(inner, cwd, depth + 1)
        try:
            tokens = tokenize(text)
        except ValueError as error:
            self.finding.add(BLOCK, f"could not parse the command ({error}).")
            return
        all_words = [token for token in tokens if not is_operator(token)]
        for segment in segments(tokens):
            cwd = self.segment(segment, cwd, bodies, all_words, depth)

    def segment(self, segment, cwd, bodies, all_words, depth):
        words, writes, reads = split_redirections(segment)
        self.paths(writes, cwd, "redirection writes to")
        name, arguments = command_of(words)
        if name is None:
            return cwd
        flags, targets = short_flags(arguments), operands(arguments)
        if name in ("cd", "pushd"):
            if not targets:
                return os.path.expanduser("~")
            return cwd if "$" in targets[0] or targets[0] == "-" else absolute(targets[0], cwd)
        if name in ("rm", "rmdir", "unlink", "shred", "mv"):
            self.paths(targets, cwd, f"{name} changes", contains=True)
        elif name in ("truncate", "touch", "tee"):
            self.paths(targets, cwd, f"{name} writes")
        elif name in ("cp", "install", "rsync"):
            destination = [a.split("=", 1)[1] for a in arguments if a.startswith("--target-directory=")]
            destination += [arguments[i + 1] for i, a in enumerate(arguments[:-1]) if a == "-t"]
            destination += targets[-1:]
            recursive = any(f in flags for f in "rRa") or "--recursive" in arguments or "--archive" in arguments
            self.paths(destination, cwd, f"{name} writes", contains=recursive)
        elif name == "ln":
            self.paths(targets, cwd, "ln links")
        elif name == "dd":
            self.paths([a[3:] for a in arguments if a.startswith("of=")], cwd, "dd writes")
        elif name in ("chmod", "chown", "chgrp", "chattr", "setfacl"):
            # All operands: the mode or owner never names a guardrail path, and "-x" is a mode, not an option.
            self.paths(targets, cwd, f"{name} changes", contains="R" in flags)
        elif name == "sed" and ("i" in flags or any(a.startswith("--in-place") for a in arguments)):
            self.paths(targets, cwd, "sed -i edits")
        elif name in ("awk", "gawk") and "inplace" in arguments:
            self.paths(targets, cwd, "awk -i inplace edits")
        elif name in SHELLS and "c" in flags:
            index = next(i for i, a in enumerate(arguments) if a.startswith("-") and "c" in a[1:])
            if index + 1 < len(arguments):
                self.command(arguments[index + 1], cwd, depth + 1)
        elif name == "eval":
            self.command(" ".join(arguments), cwd, depth + 1)
        elif name == "git":
            self.git(arguments, cwd, bodies, reads)
        elif name in PATCHERS:
            self.patch(arguments, cwd, bodies, reads)
        elif name == "find" and any(a in arguments for a in
                                    ("-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fls")):
            start = []
            for argument in arguments:
                if argument.startswith(("-", "(", "!")):
                    break
                start.append(argument)
            self.paths(start or ["."], cwd, "find changes files under", contains=True)
        elif name == "xargs":
            inner, _ = command_of([a for a in arguments if not a.startswith("-")])
            if inner in ("rm", "mv", "cp", "sed", "perl", "tee", "truncate", "chmod", "ln", "patch", "git"):
                self.paths(all_words, cwd, f"xargs {inner} may change", contains=True)
        if INTERPRETERS.match(name):
            self.interpreter(name, arguments, cwd, bodies, flags, targets)
        return cwd

    def interpreter(self, name, arguments, cwd, bodies, flags, targets):
        if name == "perl" and "i" in flags:
            self.paths(targets, cwd, "perl -i edits")
        for i, argument in enumerate(arguments[:-1]):
            if argument in INLINE_CODE_FLAGS or (argument.startswith("-") and not argument.startswith("--")
                                                 and argument[-1:] in "ceE" and name != "perl"):
                self.mentions(arguments[i + 1], cwd, f"{name} inline code names")
            elif name == "perl" and argument.startswith("-") and argument[-1:] in "eE":
                self.mentions(arguments[i + 1], cwd, "perl inline code names")
        for body in bodies:
            self.mentions(body, cwd, f"{name} script on stdin names")

    def git(self, arguments, cwd, bodies, reads):
        i = 0
        while i < len(arguments) and arguments[i].startswith("-"):
            option = arguments[i]
            value = arguments[i + 1] if i + 1 < len(arguments) else ""
            if option == "-c" and "core.hookspath" in value.casefold():
                self.finding.add(BLOCK, "disabling git hooks skips verification.", SKIP_SUFFIX)
            if option == "-C" and value:
                cwd = absolute(value, cwd)
            i += 2 if option in ("-c", "-C", "--git-dir", "--work-tree", "--namespace") else 1
        if i >= len(arguments):
            return
        sub, rest = arguments[i], arguments[i + 1:]
        if "--no-verify" in rest and sub in ("commit", "push", "merge", "rebase", "am", "cherry-pick", "pull",
                                            "revert"):
            self.finding.add(BLOCK, f"git {sub} --no-verify skips verification.", SKIP_SUFFIX)
        if sub == "commit" and self.commit_skips_hooks(rest):
            self.finding.add(BLOCK, "git commit -n skips verification.", SKIP_SUFFIX)
        if sub == "config" and any("core.hookspath" in a.casefold() for a in rest):
            self.finding.add(BLOCK, "disabling git hooks skips verification.", SKIP_SUFFIX)
        if sub in ("checkout", "restore", "rm", "mv", "update-index"):
            # A branch or commit operand is checked too: it only matters if it is named like a guardrail path.
            values = {"-b", "-B", "--source", "-s", "--orphan"}
            skipped = {rest[j + 1] for j, a in enumerate(rest[:-1]) if a in values}
            self.paths([a for a in operands(rest) if a not in skipped], cwd, f"git {sub} changes", contains=True)
        if sub in ("apply", "am"):
            self.patch(rest, cwd, bodies, reads)

    @staticmethod
    def commit_skips_hooks(arguments):
        takes_value = set("mFCct")
        long_values = {"--message", "--file", "--author", "--date", "--reuse-message", "--reedit-message",
                       "--fixup", "--squash", "--template", "--trailer", "--cleanup"}
        skip_next = False
        for argument in arguments:
            if skip_next:
                skip_next = False
            elif argument == "--":
                return False
            elif argument.startswith("--"):
                skip_next = argument in long_values
            elif argument.startswith("-") and len(argument) > 1:
                for index, letter in enumerate(argument[1:]):
                    if letter == "n":
                        return True
                    if letter in takes_value:
                        skip_next = index == len(argument) - 2
                        break
        return False

    def patch(self, arguments, cwd, bodies, reads):
        texts = list(bodies)
        files = [a for a in operands(arguments)] + [arguments[i + 1] for i, a in enumerate(arguments[:-1])
                                                    if a in ("-i", "--input")] + reads
        for name in files:
            content = read_small(name, cwd)
            if content is not None:
                texts.append(content)
        targets = patch_targets(texts)
        if not targets:
            self.finding.add(BLOCK, "cannot tell which files the patch changes.")
        self.paths(targets, cwd, "patch changes")
        self.paths(operands(arguments), cwd, "patch changes")


# ---------------------------------------------------------------- entry point

def is_proposed(text):
    """True if the tags before 'Feature:' include @proposed."""
    tags = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("Feature:"):
            return "@proposed" in tags
        if line.startswith("@"):
            tags += line.split()
    return False


def strings(tool_input, *keys):
    found = []
    for key, value in tool_input.items():
        if key in keys and isinstance(value, str):
            found.append(value)
        elif isinstance(value, list):
            found += [s for item in value if isinstance(item, dict) for s in strings(item, *keys)]
    return found


def feature_write_level(path, tool_input):
    """None if an agent may make this write to a feature file, else ASK."""
    if not path.endswith(".feature"):
        return ASK
    content = strings(tool_input, "content", "file_text")
    removed = strings(tool_input, "old_string", "old_str")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as handle:
                current = handle.read()
        except OSError:
            return ASK
        if not is_proposed(current):
            return ASK
        if any(not is_proposed(text) for text in content) or any("@proposed" in text for text in removed):
            return ASK
        return None
    return None if content and all(is_proposed(text) for text in content) else ASK


def check_write(event, rules, finding):
    cwd = working_dir(event)
    paths = list(paths_in(event["tool_input"]))
    if not paths:
        finding.add(BLOCK, "guard found no file path in a write call.")
    for path in paths:
        level = path_level(path, cwd, rules)
        shown = os.path.relpath(absolute(path, cwd), ROOT)
        if level == FEATURE:
            if feature_write_level(os.path.realpath(absolute(path, cwd)), event["tool_input"]):
                finding.add(ASK, f"{shown} is an approved feature. Agents may only add or edit feature files "
                                 "tagged @proposed (before 'Feature:') and must not remove that tag.")
        elif level:
            finding.add(level, f"{shown} is a guardrail file.")


def check_shell(event, rules, finding):
    command = event["tool_input"].get("command", "")
    if not isinstance(command, str):
        finding.add(BLOCK, "shell call without a command string.")
        return
    ShellCheck(rules, finding).command(command, working_dir(event))


def block(reason, suffix=FILE_SUFFIX):
    print(f"BLOCKED: {reason} {suffix}", file=sys.stderr)
    sys.exit(2)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "write"
    can_ask = "--can-ask" in sys.argv[2:]
    if mode not in ("write", "shell"):
        block(f"unknown guard mode {mode!r}.")
    try:
        event = read_event(sys.stdin)
    except (ValueError, OSError) as error:
        block(f"guard could not read the hook input ({error}).")
    try:
        rules = load_rules()
    except GuardError as error:
        block(str(error))
    finding = Finding()
    (check_write if mode == "write" else check_shell)(event, rules, finding)
    if finding.level == BLOCK:
        block(finding.reason, finding.suffix)
    if finding.level == ASK:
        reason = (f"{finding.reason} This is an architect-approvable file (architecture rule or threshold). "
                  "Approve only after the decision is recorded in docs/adr/.")
        if not can_ask:
            block(f"{finding.reason} It needs architect approval, and this agent cannot ask in-session. "
                  "Ask the user to make the edit.")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
