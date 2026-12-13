#!/usr/bin/env python3
"""FF-SEC-GUARDRAILS-CI: every commit of a pull request that changes a developer-only file is signed by a code
owner, as verified by GitHub.

Runs in .github/workflows/guardrails.yml on pull_request_target: the workflow and this script come from the
base branch, so a pull request cannot change them, and no code from the pull request runs. The rules
(guard.py, scripts/lang/protected.txt) and the owners (.github/CODEOWNERS) are read from the base branch too.
A commit passes when GitHub reports a valid signature and the committer is a GitHub user named in CODEOWNERS.
Commits GitHub signs itself (web edits, API commits: committer "web-flow") do not count, because anyone with
a token can create them. Merge commits count with their changes against the first parent.

Environment: GITHUB_REPOSITORY, PR_NUMBER, GITHUB_TOKEN (read access), GITHUB_API_URL (optional).
"""
import json
import os
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in developer-only folders (integrity.py reports any)
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guard import ROOT, load_rules  # noqa: E402
from integrity import developer_only  # noqa: E402

CODEOWNERS = os.path.join(ROOT, ".github", "CODEOWNERS")
OWNER = re.compile(r"@([A-Za-z0-9-]+)(?:\s|$)")  # users; @org/team entries are not supported


def owners(path=CODEOWNERS):
    with open(path, encoding="utf-8") as handle:
        text = "\n".join(line.split("#", 1)[0] for line in handle)
    return {name.casefold() for name in OWNER.findall(text)}


def github(path, token, api=None):
    api = api or os.environ.get("GITHUB_API_URL", "https://api.github.com")
    request = urllib.request.Request(f"{api}{path}", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def pull_request_commits(repository, number, fetch):
    commits, page = [], 1
    while True:
        batch = fetch(f"/repos/{repository}/pulls/{number}/commits?per_page=100&page={page}")
        commits += batch
        if len(batch) < 100:
            return commits
        page += 1


def problems(repository, number, fetch, allowed, rules):
    found = []
    for listed in pull_request_commits(repository, number, fetch):
        sha = listed["sha"]
        detail = fetch(f"/repos/{repository}/commits/{sha}")
        files = []
        for changed in detail.get("files", []):
            files += [changed.get("filename", ""), changed.get("previous_filename", "")]
        touched = sorted({path for path in files if path and developer_only(path, rules)})
        if not touched:
            continue
        verification = detail.get("commit", {}).get("verification", {})
        committer = ((detail.get("committer") or {}).get("login") or "").casefold()
        where = f"{sha[:12]} changes {', '.join(touched[:5])}{' …' if len(touched) > 5 else ''}"
        if not verification.get("verified") or verification.get("reason") != "valid":
            found.append(f"{where}: signature not verified by GitHub ({verification.get('reason', 'unsigned')})")
        elif committer not in allowed:
            found.append(f"{where}: signed by {committer or 'an unknown committer'}, not a code owner")
    return found


def main():
    repository, number = os.environ["GITHUB_REPOSITORY"], os.environ["PR_NUMBER"]
    token = os.environ["GITHUB_TOKEN"]
    allowed = owners()
    if not allowed:
        print("FF-SEC-GUARDRAILS-CI: .github/CODEOWNERS names no GitHub user", file=sys.stderr)
        return 1
    found = problems(repository, number, lambda path: github(path, token), allowed, load_rules())
    if found:
        print("FF-SEC-GUARDRAILS-CI FAILED: developer-only files may change only in commits a code owner signed.",
              *(f"  - {problem}" for problem in found),
              "The developer re-creates these changes in their own signed commits (git commit -S).",
              sep="\n", file=sys.stderr)
        return 1
    print("FF-SEC-GUARDRAILS-CI passed: developer-only files unchanged or changed in owner-signed commits")
    return 0


if __name__ == "__main__":
    sys.exit(main())
