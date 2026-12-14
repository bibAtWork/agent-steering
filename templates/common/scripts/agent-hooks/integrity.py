#!/usr/bin/env python3
"""FF-SEC-GUARDRAILS: developer-only files change only in commits the developer signed.

Developer-only files are the guard's "block" rules (COMMON_RULES in guard.py and scripts/lang/protected.txt):
agent configuration and hooks, scripts, CI, policy and the documents agents follow. Owner decision: a change to
one of them counts only in a commit signed with the developer's key. An agent cannot sign: Claude Code's
sandbox hides ~/.ssh and ~/.gnupg from the commands it runs, and the key needs a passphrase or a hardware touch.
This also covers code the agent wrote that runs outside any sandbox (build scripts and tests that the Stop
hook's verify run executes).

Checks, all local and offline:
  1. No uncommitted change (staged, unstaged or untracked) to a developer-only file.
  2. Every commit since the base that changes a developer-only file has a good signature (git %G? = G or U).
     A signature git cannot check here (no gpg.ssh.allowedSignersFile for SSH keys, or an unknown GPG key)
     passes with a warning; the CI job (integrity_ci.py) checks it against GitHub's verification.
  3. Claude Code's sandbox settings are strict and cover every existing guardrail path (agent_config.py).
The base is $GUARDRAIL_BASE, else the merge base with the remote default branch; without one, only checks 1
and 3 run. Usage: integrity.py [--record]   (--record writes build/verify/results/FF-SEC-GUARDRAILS)
"""
import os
import subprocess
import sys

sys.dont_write_bytecode = True  # no __pycache__ in developer-only folders (integrity.py reports any)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guard import BLOCK, ROOT, SAFE_GIT, load_rules, rule_level  # noqa: E402
import agent_config  # noqa: E402

CHECK = "FF-SEC-GUARDRAILS"
GOOD = {"G", "U"}  # good signature (U: key validity unknown, still made with the key)
UNCHECKABLE = {"E"}  # signed, but git cannot check it here
BASES = ("origin/HEAD", "origin/main", "origin/master")
HOW = ("Agents cannot change developer-only files. Tell the user which files changed; the developer reviews "
       "them and commits changes they want with their own signed commit (git commit -S).")


def git(*arguments, check=True):
    result = subprocess.run([*SAFE_GIT, *arguments], cwd=ROOT, capture_output=True, text=True)
    if check and result.returncode != 0:
        raise RuntimeError(f"git {' '.join(arguments)}: {result.stderr.strip()}")
    return result.stdout if result.returncode == 0 else None


def developer_only(path, rules):
    rel = path.replace(os.sep, "/").strip("/").casefold()
    return not rel.startswith(".git/") and rule_level(rel, rules, False) == BLOCK


def uncommitted(rules):
    """Developer-only paths with staged, unstaged or untracked changes (renames: both names)."""
    output = git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignored=no")
    entries, paths = output.split("\0"), []
    i = 0
    while i < len(entries):
        entry = entries[i]
        if len(entry) > 3:
            paths.append(entry[3:])
            if entry[0] in "RC" and i + 1 < len(entries):
                paths.append(entries[i + 1])
                i += 1
        i += 1
    return sorted({path for path in paths if developer_only(path, rules)})


def base_commit():
    explicit = os.environ.get("GUARDRAIL_BASE")
    if explicit:
        return git("rev-parse", "--verify", "--end-of-options", f"{explicit}^{{commit}}").strip()
    for ref in BASES:
        if git("rev-parse", "--verify", "--quiet", ref, check=False):
            base = git("merge-base", "HEAD", ref, check=False)
            if base:
                return base.strip()
    return None


def signed(sha):
    header = git("cat-file", "commit", sha).split("\n\n", 1)[0]
    return "\ngpgsig " in header or "\ngpgsig-sha256 " in header


def unsigned_commits(base, rules):
    """(failures, warnings) for commits since base that change developer-only files."""
    failures, warnings = [], []
    for sha in git("rev-list", "--reverse", f"{base}..HEAD").split():
        changed = git("diff-tree", "--no-commit-id", "--name-only", "-r", "--root", "--diff-merges=first-parent",
                      "--no-renames", sha).split("\n")
        touched = [path for path in changed if path and developer_only(path, rules)]
        if not touched:
            continue
        status = git("log", "-1", "--format=%G?", sha).strip()
        line = f"{sha[:12]} changes {', '.join(touched[:5])}{' …' if len(touched) > 5 else ''}"
        # Git reports an SSH signature it cannot check (no gpg.ssh.allowedSignersFile) as N, not E.
        if status in UNCHECKABLE or (status == "N" and signed(sha)):
            warnings.append(f"{line}: signed, but git cannot check the signature here; CI checks it. To check "
                            "it locally too, configure gpg.ssh.allowedSignersFile (SSH) or import the key (GPG)")
        elif status not in GOOD:
            failures.append(f"{line}: not signed by the developer (signature status {status})")
    return failures, warnings


def problems():
    rules = load_rules()
    failures, warnings = [], []
    dirty = uncommitted(rules)
    if dirty:
        failures.append("uncommitted changes to developer-only files: " + ", ".join(dirty))
    base = base_commit()
    if base:
        found, warned = unsigned_commits(base, rules)
        failures += found
        warnings += warned
    else:
        warnings.append("no base branch found (origin/HEAD, origin/main, origin/master): only uncommitted "
                        "changes were checked; CI checks the commits")
    failures += [f"agent sandbox: {problem}" for problem in agent_config.problems()]
    return failures, warnings


def record(result):
    folder = os.path.join(ROOT, "build", "verify", "results")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, CHECK), "w", encoding="utf-8") as handle:
        handle.write(result + "\n")


def main():
    try:
        failures, warnings = problems()
    except (RuntimeError, OSError) as error:
        failures, warnings = [f"cannot check the guardrail files: {error}"], []
    for warning in warnings:
        print(f"WARNING: {CHECK}: {warning}")
    if failures:
        print(f"{CHECK} FAILED:", *(f"  - {failure}" for failure in failures), HOW, sep="\n", file=sys.stderr)
    if "--record" in sys.argv[1:]:
        record(f"fail {'; '.join(failures)}" if failures else "pass developer-only files unchanged or signed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
