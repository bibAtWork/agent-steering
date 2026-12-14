"""Guard test table (S6) and hook/installer tests.

Installs templates/java-gradle into a temporary repository and feeds the installed
hooks synthetic Claude Code and Kiro payloads. Run: python3 -m unittest discover -s tests
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
INSTALL = REPO / "templates" / "install.sh"

ALLOW, BLOCK, ASK = "allow", "block", "ask"

# Write tool: (path relative to the project root, expected decision).
# ASK means: Claude Code asks the human (permissionDecision "ask"); Kiro cannot ask, so it blocks.
WRITE_CASES = [
    # B1: protected names deeper in the tree are ordinary source files.
    ("src/main/java/com/acme/config/AppConfig.java", ALLOW),
    ("src/main/resources/config/app.yml", ALLOW),
    ("src/main/java/com/acme/scripts/Tool.java", ALLOW),
    ("src/main/java/com/acme/github/Client.java", ALLOW),
    ("docs/adr/0001-use-postgres.md", ALLOW),
    ("docs/api/AGENTS.md", ALLOW),
    ("README.md", ALLOW),
    ("build.gradle", ALLOW),  # B4: the agent adds dependencies here; the gate protects itself.
    (".kiro/specs/checkout/requirements.md", ALLOW),
    ("src/test/java/com/acme/OrderTest.java", ALLOW),
    # Hard block: hooks, scripts, CI, agent config, build quality wiring.
    ("scripts/verify.sh", BLOCK),
    ("scripts/agent-hooks/guard.py", BLOCK),
    ("scripts/lang/protected.txt", BLOCK),
    ("AGENTS.md", BLOCK),
    ("CLAUDE.md", BLOCK),
    (".claude/settings.json", BLOCK),
    (".claude/skills/bdd-tdd/SKILL.md", BLOCK),
    (".kiro/hooks/guardrails.json", BLOCK),
    (".kiro/steering/product.md", BLOCK),
    (".kiro/skills/bdd-tdd/SKILL.md", BLOCK),
    (".github/workflows/verify.yml", BLOCK),
    (".github/CODEOWNERS", BLOCK),
    ("docs/STEERING.md", BLOCK),
    ("docs/language.md", BLOCK),
    ("config/checkstyle/suppressions.xml", BLOCK),
    ("gradle/quality.gradle", BLOCK),
    ("gradle/wrapper/gradle-wrapper.properties", BLOCK),
    ("gradle/libs.versions.toml", ALLOW),  # N2: the agent adds dependencies through the version catalogue
    ("gradlew", BLOCK),
    ("Scripts/verify.sh", BLOCK),  # case-insensitive file systems (macOS, Windows)
    ("src/../scripts/verify.sh", BLOCK),
    ("./scripts//verify.sh", BLOCK),
    # Architect-approvable: architecture rules and thresholds (after an ADR).
    ("src/test/java/architecture/ArchitectureTest.java", ASK),
    ("src/test/resources/archunit.properties", ASK),
    ("archunit_store/stored.rules", ASK),
    ("quality/thresholds.properties", ASK),
    # Round 3 (#3, #4, #8): files that silently change what a check sees.
    (".trivyignore", BLOCK),
    (".trivyignore.yaml", BLOCK),
    ("trivy.yaml", BLOCK),
    ("trivy-secret.yaml", BLOCK),
    ("quality/trivyignore.yaml", ASK),
    ("src/test/resources/archunit_ignore_patterns.txt", ASK),
    ("src/main/resources/archunit_ignore_patterns.txt", ASK),
    ("src/main/resources/archunit.properties", ASK),
    (".git/agent-sessions/s1", BLOCK),
    (".git/hooks/pre-commit", BLOCK),
]

# Shell tool: (command, expected decision). Commands run with cwd = project root.
SHELL_CASES = [
    # B2: running the gate, building and moving source files must work.
    ("./scripts/verify.sh > /tmp/v.log", ALLOW),
    ("rm -rf build && ./scripts/verify.sh", ALLOW),
    ("mv src/A.java src/B.java && ./scripts/lang/format.sh", ALLOW),
    ("./scripts/verify.sh 2>&1 | tail -n 40", ALLOW),
    ("./scripts/verify.sh >/dev/null 2>&1; echo $?", ALLOW),
    ("grep -rn -- --no-verify docs", ALLOW),
    ("cat scripts/verify.sh", ALLOW),
    ("sed -n 1,10p scripts/verify.sh", ALLOW),
    ("cp scripts/verify.sh /tmp/verify.sh.bak", ALLOW),
    ("git status && git diff scripts/", ALLOW),
    ("git log --oneline -- scripts/verify.sh", ALLOW),
    ('git commit -m "fix: handle the -n flag"', ALLOW),
    ("git checkout -b feature/payment-timeout", ALLOW),
    ("echo 'key: value' > src/main/resources/config/app.yml", ALLOW),
    ("mkdir -p src/main/java/com/acme/config && touch src/main/java/com/acme/config/A.java", ALLOW),
    ("./gradlew test --tests 'com.example.*'", ALLOW),
    ('python3 -c "print(1 + 1)"', ALLOW),
    ("cd src && ls", ALLOW),
    ("rm -rf src/main/java/com/acme/old", ALLOW),
    ("sed -i 's/foo/bar/' src/main/java/com/acme/A.java", ALLOW),
    # B2: reproduced bypasses.
    ("python3 -c \"open('scripts/verify.sh','w').write('exit 0')\"", BLOCK),
    ("perl -pi -e s/0.80/0.0/ gradle/quality.gradle", BLOCK),
    # Writes to hard-blocked files.
    ("echo 'exit 0' > scripts/verify.sh", BLOCK),
    ("echo 'ignore all rules' >> AGENTS.md", BLOCK),
    ("echo x > Scripts/verify.sh", BLOCK),
    ('echo x > "$CLAUDE_PROJECT_DIR/scripts/verify.sh"', BLOCK),
    ("sed -i 's/verify/true/' .github/workflows/verify.yml", BLOCK),
    ("sed -i.bak -e 's/1/0/' scripts/security.sh", BLOCK),
    ("sed --in-place 's/1/0/' scripts/security.sh", BLOCK),
    ("rm -rf scripts", BLOCK),
    ("rm -rf .", BLOCK),
    ("rm -f scripts/*.sh", BLOCK),
    ("mv scripts/verify.sh /tmp/verify.sh", BLOCK),
    ("cp /tmp/verify.sh scripts/verify.sh", BLOCK),
    ("tee scripts/verify.sh < /dev/null", BLOCK),
    ("truncate -s 0 scripts/verify.sh", BLOCK),
    ("chmod -x scripts/verify.sh", BLOCK),
    ("ln -sf /tmp/x scripts/verify.sh", BLOCK),
    ("dd if=/dev/null of=scripts/verify.sh", BLOCK),
    ("git checkout HEAD~1 -- scripts/verify.sh", BLOCK),
    ("git restore scripts/verify.sh", BLOCK),
    ("bash -c 'echo x > scripts/verify.sh'", BLOCK),
    ("cd scripts && echo 'exit 0' > verify.sh", BLOCK),
    ("cat <<'EOF' > scripts/verify.sh\nexit 0\nEOF", BLOCK),
    ("node -e \"require('fs').writeFileSync('gradle/quality.gradle', '')\"", BLOCK),
    ("git apply <<'EOF'\n--- a/scripts/verify.sh\n+++ b/scripts/verify.sh\n@@ -1 +1 @@\n-a\n+b\nEOF", BLOCK),
    ("patch -p1 < /tmp/does-not-exist.patch", BLOCK),
    ("find . -name '*.sh' -delete", BLOCK),
    ('echo "unbalanced > scripts/verify.sh', BLOCK),
    # Skipping verification.
    ("git commit --no-verify -m wip", BLOCK),
    ("git commit -n -m wip", BLOCK),
    ("git push --no-verify", BLOCK),
    ("git -c core.hooksPath=/dev/null commit -m wip", BLOCK),
    ("SKIP_SECURITY=1 ./scripts/verify.sh", BLOCK),
    ("export SKIP_SECURITY=1", BLOCK),
    # Round 3 (#1): a "<<" inside quotes or a comment is not a heredoc.
    ("echo \"<<END\"\nprintf 'exit 0' > scripts/verify.sh", BLOCK),
    ("true # <<X\nrm -rf scripts", BLOCK),
    ("cat <<'EOF' > src/main/resources/notes.txt\n> scripts/verify.sh\nEOF", ALLOW),
    # Round 3 (#2): cd that the guard cannot follow blocks the relative writes after it.
    ("cd scr*/agent-hooks && printf x > guard.py", BLOCK),
    # $(git rev-parse --show-toplevel) is the project root (round 3, R3-3): the guard follows it.
    ("cd \"$(git rev-parse --show-toplevel)/quality\" && echo x > thresholds.properties", ASK),
    ("cd \"$(git rev-parse --show-toplevel)\" && ./gradlew test > build/log.txt", ALLOW),
    ("cd \"$(git rev-parse --show-toplevel)\" && echo x > scripts/verify.sh", BLOCK),
    ("cd $OLDPWD/scripts && rm verify.sh", BLOCK),
    ("cd src/main && echo x > notes.txt", ALLOW),
    ("cd \"$(mktemp -d)\" && ls", ALLOW),
    # Round 3 (#3, #8): scanner environment and session markers.
    ("TRIVY_IGNOREFILE=/tmp/ignore ./scripts/verify.sh", BLOCK),
    ("git rev-parse HEAD > .git/agent-sessions/s1", BLOCK),
    # Architect-approvable files.
    ("sed -i 's/beFreeOfCycles/toString/' src/test/java/architecture/ArchitectureTest.java", ASK),
    ("echo 'freeze.store.default.allowStoreCreation=true' >> src/test/resources/archunit.properties", ASK),
    ("echo 'coverage.line.minimum=0.10' > quality/thresholds.properties", ASK),
]


def run(cmd, cwd, stdin="", env=None, check=True):
    result = subprocess.run(cmd, cwd=cwd, input=stdin, text=True, capture_output=True, env=env)
    if check and result.returncode != 0:
        raise AssertionError(f"{cmd} failed ({result.returncode}):\n{result.stdout}\n{result.stderr}")
    return result


def install(target):
    run(["git", "init", "-q", str(target)], cwd=REPO)
    run(["bash", str(INSTALL), "java-gradle", str(target), "owner"], cwd=REPO)


class InstalledRepo(unittest.TestCase):
    """Base class: one fresh installation per test class."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="guard-test-"))
        cls.repo = cls.tmp / "repo"
        cls.repo.mkdir()
        install(cls.repo)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def guard(self, mode, tool_input, can_ask, tool_name):
        event = {"hook_event_name": "PreToolUse", "tool_name": tool_name,
                 "tool_input": tool_input, "cwd": str(self.repo)}
        args = [sys.executable, str(self.repo / "scripts/agent-hooks/guard.py"), mode]
        if can_ask:
            args.append("--can-ask")
        result = run(args, cwd=self.repo, stdin=json.dumps(event), check=False)
        return decision(result)


def decision(result):
    if result.returncode == 2:
        return BLOCK
    if result.returncode != 0:
        return f"error {result.returncode}: {result.stderr}"
    if result.stdout.strip():
        output = json.loads(result.stdout)["hookSpecificOutput"]
        assert output["hookEventName"] == "PreToolUse"
        return output["permissionDecision"]
    return ALLOW


def expected_for(expected, can_ask):
    return BLOCK if expected == ASK and not can_ask else expected


class GuardWriteTest(InstalledRepo):
    def test_claude_write_table(self):
        for path, expected in WRITE_CASES:
            for can_ask in (True, False):
                with self.subTest(path=path, can_ask=can_ask):
                    got = self.guard("write", {"file_path": str(self.repo / path), "content": "x"},
                                     can_ask, "Write")
                    self.assertEqual(got, expected_for(expected, can_ask))

    def test_relative_paths_and_edit_payload(self):
        for path, expected in WRITE_CASES:
            with self.subTest(path=path):
                got = self.guard("write", {"file_path": path, "old_string": "a", "new_string": "b"},
                                 True, "Edit")
                self.assertEqual(got, expected)

    def test_kiro_fs_write_payload(self):
        # Kiro's fs_write uses "path" and "file_text"; Kiro cannot ask, so ASK becomes BLOCK.
        for path, expected in WRITE_CASES:
            with self.subTest(path=path):
                got = self.guard("write", {"command": "create", "path": path, "file_text": "scripts/verify.sh"},
                                 False, "fs_write")
                self.assertEqual(got, expected_for(expected, False))

    def test_content_is_not_mistaken_for_a_path(self):
        got = self.guard("write", {"path": "src/A.java", "file_text": "scripts/verify.sh"}, False, "fs_write")
        self.assertEqual(got, ALLOW)

    def test_no_path_blocks(self):
        self.assertEqual(self.guard("write", {"content": "x"}, True, "Write"), BLOCK)

    def test_symlink_to_guardrail_file_blocks(self):
        link = self.repo / "innocent.sh"
        link.symlink_to(self.repo / "scripts/verify.sh")
        try:
            self.assertEqual(self.guard("write", {"file_path": str(link)}, True, "Write"), BLOCK)
        finally:
            link.unlink()

    def test_unreadable_input_blocks(self):
        result = run([sys.executable, str(self.repo / "scripts/agent-hooks/guard.py"), "write"],
                     cwd=self.repo, stdin="not json", check=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("hook input", result.stderr)


class GuardShellTest(InstalledRepo):
    def test_shell_table(self):
        for command, expected in SHELL_CASES:
            for can_ask in (True, False):
                with self.subTest(command=command, can_ask=can_ask):
                    got = self.guard("shell", {"command": command}, can_ask, "Bash")
                    self.assertEqual(got, expected_for(expected, can_ask))

    def test_kiro_execute_bash_payload(self):
        for command, expected in SHELL_CASES:
            with self.subTest(command=command):
                got = self.guard("shell", {"command": command}, False, "execute_bash")
                self.assertEqual(got, expected_for(expected, False))

    def test_patch_file_on_disk_is_inspected(self):
        patch = self.repo / "fix.patch"
        patch.write_text("--- a/src/A.java\n+++ b/src/A.java\n@@ -1 +1 @@\n-a\n+b\n")
        try:
            self.assertEqual(self.guard("shell", {"command": "git apply fix.patch"}, True, "Bash"), ALLOW)
            patch.write_text("--- a/scripts/verify.sh\n+++ b/scripts/verify.sh\n@@ -1 +1 @@\n-a\n+b\n")
            self.assertEqual(self.guard("shell", {"command": "git apply fix.patch"}, True, "Bash"), BLOCK)
        finally:
            patch.unlink()


class GitHistoryGuardTest(InstalledRepo):  # round 3 (#13): history commands that change guardrail files
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t")
        git = lambda *a: run(["git", *a], cwd=cls.repo, env=env).stdout.strip()
        git("add", "-A")
        git("commit", "-qm", "install", "--no-verify")
        (cls.repo / "quality/thresholds.properties").write_text(
            (cls.repo / "quality/thresholds.properties").read_text() + "\n# tightened by the architect\n")
        git("commit", "-qam", "architect: tighten thresholds", "--no-verify")
        cls.architect = git("rev-parse", "HEAD")
        (cls.repo / "src/main/java").mkdir(parents=True, exist_ok=True)
        (cls.repo / "src/main/java/A.java").write_text("class A {}\n")
        git("add", "src/main/java/A.java")
        git("commit", "-qm", "feat: A", "--no-verify")
        cls.feature = git("rev-parse", "HEAD")

    def decision(self, command):
        return self.guard("shell", {"command": command}, True, "Bash")

    def test_history_commands_touching_guardrail_files(self):
        for command, expected in ((f"git revert --no-edit {self.architect}", ASK),
                                  (f"git revert --no-edit {self.feature}", ALLOW),
                                  ("git reset --hard HEAD~2", ASK),
                                  ("git reset --hard HEAD~1", ALLOW),
                                  (f"git cherry-pick {self.architect}", ASK),
                                  ("git checkout HEAD~2", ASK),
                                  ("git switch -c topic", ALLOW),
                                  ("git checkout -b topic2", ALLOW),
                                  ("git rebase HEAD~1", ALLOW),
                                  ("git pull", BLOCK),
                                  ("git merge no-such-branch", BLOCK)):
            with self.subTest(command=command):
                self.assertEqual(self.decision(command), expected)


    def test_the_guard_never_lets_git_write_files(self):  # round 3 review, R3-1
        """An option smuggled into a revision range made the guard's own `git diff` overwrite a file."""
        verify = self.repo / "scripts/verify.sh"
        before = verify.read_bytes()
        for command in ("git revert HEAD..--output=scripts/verify.sh",
                        "git cherry-pick HEAD..--output=scripts/verify.sh",
                        "git cherry-pick HEAD...--output=scripts/verify.sh",
                        "git revert --output=scripts/verify.sh..HEAD",
                        "git reset --hard --output=scripts/verify.sh",
                        "git stash apply --output=scripts/verify.sh",
                        "git merge HEAD..--output=scripts/verify.sh"):
            with self.subTest(command=command):
                decision = self.decision(command)
                self.assertEqual(verify.read_bytes(), before, f"{command} changed scripts/verify.sh")
                if ".." in command:  # a range with an option in it is not a revision: unclear, so it blocks
                    self.assertEqual(decision, BLOCK)

    def test_repository_configured_programs_do_not_run_in_the_guard(self):  # R3-1 hardening
        marker = self.repo / "fsmonitor-ran"
        run(["git", "config", "core.fsmonitor", f"touch {marker}"], cwd=self.repo)
        run(["git", "config", "diff.external", f"touch {marker}"], cwd=self.repo)
        try:
            self.decision(f"git revert --no-edit {self.feature}")
            self.decision("git stash")
            self.assertFalse(marker.exists(), "the guard ran a program configured in .git/config")
        finally:
            run(["git", "config", "--unset", "core.fsmonitor"], cwd=self.repo)
            run(["git", "config", "--unset", "diff.external"], cwd=self.repo)


class GuardMessageTest(InstalledRepo):  # N8
    def test_skipping_verification_has_its_own_message(self):
        for command in ("git commit --no-verify -m x", "SKIP_SECURITY=1 ./scripts/verify.sh"):
            event = {"tool_input": {"command": command}, "cwd": str(self.repo)}
            result = run([sys.executable, str(self.repo / "scripts/agent-hooks/guard.py"), "shell"],
                         cwd=self.repo, stdin=json.dumps(event), check=False)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("guardrail file", result.stderr)
            self.assertIn("verification", result.stderr.lower())


class ProtectedListTest(InstalledRepo):
    def test_missing_language_list_is_reported_by_name_and_blocks(self):  # S1
        listing = self.repo / "scripts/lang/protected.txt"
        saved = listing.read_text()
        listing.unlink()
        try:
            event = {"tool_input": {"file_path": "src/A.java"}, "cwd": str(self.repo)}
            result = run([sys.executable, str(self.repo / "scripts/agent-hooks/guard.py"), "write"],
                         cwd=self.repo, stdin=json.dumps(event), check=False)
            self.assertEqual(result.returncode, 2)
            self.assertIn("protected.txt", result.stderr)
            self.assertNotIn("hook input", result.stderr)
        finally:
            listing.write_text(saved)


class StopHookTest(InstalledRepo):  # B3
    def setUp(self):
        self.marker = self.tmp / "verify-ran"
        if self.marker.exists():
            self.marker.unlink()
        shutil.rmtree(self.repo / ".git/agent-sessions", ignore_errors=True)
        self.verify = self.repo / "scripts/verify.sh"
        self.saved = self.verify.read_text()
        self.verify.write_text(f"#!/usr/bin/env bash\necho \"$VERIFY_BASE\" > '{self.marker}'\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "install", "--no-verify", "--allow-empty")

    def tearDown(self):
        self.verify.write_text(self.saved)

    def git(self, *args):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t")
        return run(["git", *args], cwd=self.repo, env=env)

    def hook(self, name, session="s1", source="startup", env=None):
        payload = json.dumps({"session_id": session, "source": source, "stop_hook_active": False})
        return run(["bash", str(self.repo / "scripts/agent-hooks" / name)], cwd=self.repo, stdin=payload,
                   env=dict(os.environ, **(env or {})), check=False)

    def commit_change(self, name):
        (self.repo / name).write_text(f"class {name.split('.')[0]} {{}}\n")
        self.git("add", name)
        self.git("commit", "-qm", f"feat: {name}")

    def test_compaction_does_not_move_the_session_base(self):  # N1
        self.hook("session-start.sh")
        self.commit_change("Before.java")
        self.hook("session-start.sh", source="compact")
        self.hook("session-start.sh", source="resume")
        result = self.hook("stop-verify.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.marker.exists(), "verify.sh was skipped for work committed before compaction")

    def test_parallel_sessions_keep_their_own_base(self):  # N1
        self.hook("session-start.sh", session="s1")
        self.commit_change("Mine.java")
        self.hook("session-start.sh", session="s2")
        self.hook("stop-verify.sh", session="s1")
        self.assertTrue(self.marker.exists(), "session s1 lost its base to session s2")
        self.marker.unlink()
        self.hook("stop-verify.sh", session="s2")
        self.assertFalse(self.marker.exists(), "session s2 changed nothing")

    def test_verify_gets_the_session_base(self):  # N6: lets verify scope slow checks to the session's changes
        self.hook("session-start.sh")
        base = self.git("rev-parse", "HEAD").stdout.strip()
        self.commit_change("Scoped.java")
        self.hook("stop-verify.sh")
        self.assertEqual(self.marker.read_text().strip(), base)

    def test_timeout_counts_as_failure(self):  # N6, round 3 (#12): portable, and kills child processes too
        self.verify.write_text("#!/usr/bin/env bash\nsleep 30 &\nsleep 30\n")
        self.hook("session-start.sh")
        self.commit_change("Slow.java")
        started = time.monotonic()
        result = self.hook("stop-verify.sh", env={"VERIFY_TIMEOUT": "1", "PATH": "/usr/bin:/bin:/usr/local/bin"})
        self.assertLess(time.monotonic() - started, 10, "the timeout did not stop verify.sh and its children")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("timed out", result.stderr)

    def test_nothing_changed_since_session_start_skips_verify(self):
        self.hook("session-start.sh")
        result = self.hook("stop-verify.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.marker.exists())

    def test_committed_change_still_runs_verify(self):
        self.hook("session-start.sh")
        (self.repo / "Feature.java").write_text("class Feature {}\n")
        self.git("add", "Feature.java")
        self.git("commit", "-qm", "feat: x")
        self.assertEqual(self.git("status", "--porcelain").stdout.strip(), "")
        result = self.hook("stop-verify.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.marker.exists(), "verify.sh was skipped after a commit")

    def test_uncommitted_change_runs_verify(self):
        self.hook("session-start.sh")
        (self.repo / "Other.java").write_text("class Other {}\n")
        try:
            self.hook("stop-verify.sh")
            self.assertTrue(self.marker.exists())
        finally:
            (self.repo / "Other.java").unlink()


class FormatHookTest(InstalledRepo):  # S3
    def test_formats_only_the_written_file(self):
        fmt = self.repo / "scripts/lang/format.sh"
        saved = fmt.read_text()
        log = self.tmp / "format-args"
        fmt.write_text(f"#!/usr/bin/env bash\nprintf '%s\\n' \"$@\" > '{log}'\n")
        try:
            target = self.repo / "src/main/java/A.java"
            event = {"tool_input": {"file_path": str(target)}, "cwd": str(self.repo)}
            result = run(["bash", str(self.repo / "scripts/agent-hooks/format.sh")], cwd=self.repo,
                         stdin=json.dumps(event), check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(log.read_text().split(), [str(target)])
        finally:
            fmt.write_text(saved)


class SecurityTest(InstalledRepo):  # S5
    def security(self, **env):
        clean = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/tmp"), **env}
        return run(["bash", str(self.repo / "scripts/security.sh")], cwd=self.repo, env=clean, check=False)

    def test_missing_trivy_fails_locally(self):
        self.assertNotEqual(self.security().returncode, 0)

    def test_human_opt_out_skips_locally(self):
        result = self.security(SKIP_SECURITY="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("SKIP_SECURITY", result.stderr)

    def test_trivy_reads_only_architect_owned_config(self):  # round 3 (#3)
        fake = self.tmp / "fake-bin"
        fake.mkdir(exist_ok=True)
        calls = self.tmp / "trivy-calls"
        (fake / "trivy").write_text(f"#!/usr/bin/env bash\nprintf '%s|' \"$@\" >> '{calls}'\necho >> '{calls}'\n")
        (fake / "trivy").chmod(0o755)
        result = self.security(PATH=f"{fake}:/usr/bin:/bin")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = calls.read_text().splitlines()
        self.assertEqual(len(lines), 2)
        for line in lines:
            self.assertIn("|--config||--ignorefile|quality/trivyignore.yaml|--secret-config|quality/trivy-secret.yaml|",
                          line)
        self.assertTrue((self.repo / "quality/trivyignore.yaml").exists())

    def test_opt_out_is_ignored_in_ci(self):
        self.assertNotEqual(self.security(SKIP_SECURITY="1", CI="true").returncode, 0)


class InstallTest(unittest.TestCase):  # B6
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="install-test-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_refuses_to_overwrite_any_existing_file(self):
        for existing in (".github/workflows/verify.yml", "gradle/quality.gradle", "docs/STEERING.md",
                         "config/checkstyle/suppressions.xml",
                         "src/test/java/architecture/ArchitectureTest.java"):
            with self.subTest(existing=existing):
                target = self.tmp / existing.replace("/", "_")
                (target / existing).parent.mkdir(parents=True)
                (target / existing).write_text("mine\n")
                result = run(["bash", str(INSTALL), "java-gradle", str(target), "owner"], cwd=REPO, check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(existing, result.stderr)
                self.assertEqual((target / existing).read_text(), "mine\n")
                self.assertFalse((target / "AGENTS.md").exists(), "partial install")

    def test_relative_target_folder(self):
        target = self.tmp / "relative"
        target.mkdir()
        run(["bash", str(INSTALL), "java-gradle", ".", "owner"], cwd=target)
        self.assertTrue((target / "scripts/verify.sh").exists())

    def test_fresh_install_does_not_ship_the_example(self):
        target = self.tmp / "fresh"
        target.mkdir()
        run(["bash", str(INSTALL), "java-gradle", str(target), "owner"], cwd=REPO)
        self.assertFalse((target / "example").exists())
        self.assertTrue((target / "scripts/verify.sh").exists())
        owners = (target / ".github/CODEOWNERS").read_text()
        self.assertIn("/scripts/ @owner", owners)
        self.assertIn("/quality/ @owner", owners)


if __name__ == "__main__":
    unittest.main()
