"""Owner decision (round 3 follow-up): developer-only files change only in commits the developer signed.

FF-SEC-GUARDRAILS (integrity.py, local), FF-SEC-GUARDRAILS-CI (integrity_ci.py, pull requests) and the agent
sandbox settings derived from the guard's rules (agent_config.py).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_guard import install, run

HERE = Path(__file__).resolve().parent
HOOKS = HERE.parent / "templates" / "common" / "scripts" / "agent-hooks"
GPG = shutil.which("gpg")


class Repo(unittest.TestCase):
    """A fresh installation with an origin/main, so integrity.py has a base."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="integrity-test-"))
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.env = dict(os.environ, GIT_AUTHOR_NAME="Dev", GIT_AUTHOR_EMAIL="dev@example.com",
                        GIT_COMMITTER_NAME="Dev", GIT_COMMITTER_EMAIL="dev@example.com",
                        GNUPGHOME=str(self.tmp / "gnupg"))
        (self.tmp / "gnupg").mkdir(mode=0o700)
        self.git("init", "-q", "-b", "main")
        install(self.repo)
        self.commit("install")
        self.git("init", "-q", "--bare", "-b", "main", str(self.tmp / "origin.git"))
        self.git("remote", "add", "origin", str(self.tmp / "origin.git"))
        self.git("push", "-q", "origin", "main")
        self.git("remote", "set-head", "origin", "main")
        self.git("checkout", "-q", "-b", "feature")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def git(self, *args):
        return run(["git", *args], cwd=self.repo, env=self.env).stdout.strip()

    def commit(self, message, sign=None):
        """sign: None (unsigned) or a GPG key id."""
        options = ["-c", "commit.gpgsign=false"] if sign is None else [
            "-c", "gpg.format=openpgp", "-c", "gpg.program=gpg", "-c", f"user.signingkey={sign}", "-c",
            "commit.gpgsign=true"]
        self.git("add", "-A")
        self.git(*options, "commit", "-qm", message, "--no-verify")

    def append(self, path, text="\n# changed\n"):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        with open(file, "a", encoding="utf-8") as handle:
            handle.write(text)

    def integrity(self):
        return subprocess.run([sys.executable, str(self.repo / "scripts/agent-hooks/integrity.py")], cwd=self.repo,
                              env=self.env, capture_output=True, text=True)

    def assertPasses(self):
        result = self.integrity()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def assertFails(self, fragment):
        result = self.integrity()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(fragment, result.stderr)
        self.assertIn("Agents cannot change developer-only files", result.stderr)


class IntegrityTest(Repo):
    def test_fresh_installation_passes_and_writes_no_bytecode(self):
        self.assertPasses()
        self.assertEqual(list(self.repo.glob("scripts/**/__pycache__")), [])

    def test_uncommitted_change_to_a_developer_only_file_fails(self):
        self.append("scripts/verify.sh")
        self.assertFails("uncommitted changes to developer-only files: scripts/verify.sh")

    def test_untracked_files_count_too(self):
        (self.repo / ".trivyignore").write_text("CVE-2026-0001\n")
        self.assertFails(".trivyignore")
        (self.repo / ".trivyignore").unlink()
        cache = self.repo / "scripts/agent-hooks/__pycache__"
        cache.mkdir()
        (cache / "guard.cpython-313.pyc").write_bytes(b"planted")  # would replace the guard's code
        self.assertFails("__pycache__")

    def test_unsigned_commit_to_a_developer_only_file_fails(self):
        self.append(".github/workflows/guardrails.yml")
        self.commit("agent: weaken CI")
        self.assertFails("not signed by the developer")

    def test_architect_files_and_code_need_no_signature(self):
        self.append("quality/thresholds.properties", "\n# tightened\n")  # approved in the session
        self.append("src/main/java/com/example/A.java", "class A {}\n")
        self.commit("feat")
        self.assertPasses()

    @unittest.skipUnless(GPG, "gpg not installed")
    def test_developer_signed_commit_passes(self):
        run(["gpg", "--batch", "--quiet", "--pinentry-mode", "loopback", "--passphrase", "",
             "--quick-gen-key", "Dev <dev@example.com>", "ed25519", "sign", "never"], cwd=self.repo, env=self.env)
        key = run(["gpg", "--list-secret-keys", "--with-colons"], cwd=self.repo, env=self.env).stdout
        key = next(line.split(":")[9] for line in key.splitlines() if line.startswith("fpr"))
        self.append("scripts/verify.sh")
        self.commit("developer: change verify", sign=key)
        self.assertPasses()
        self.append("scripts/security.sh")
        self.commit("agent: sneak in after a signed commit")
        self.assertFails("not signed by the developer")

    def test_weakened_sandbox_settings_fail_even_when_committed(self):
        settings = self.repo / ".claude/settings.json"
        data = json.loads(settings.read_text())
        data["sandbox"]["allowUnsandboxedCommands"] = True
        data["sandbox"]["excludedCommands"] = ["python3 *"]
        settings.write_text(json.dumps(data))
        self.commit("weaken sandbox")
        result = self.integrity()
        self.assertEqual(result.returncode, 1)
        self.assertIn("sandbox.allowUnsandboxedCommands must be false", result.stderr)
        self.assertIn("sandbox.excludedCommands must be empty", result.stderr)

    def test_records_its_result_for_verify(self):
        run([sys.executable, str(self.repo / "scripts/agent-hooks/integrity.py"), "--record"], cwd=self.repo,
            env=self.env)
        self.assertTrue((self.repo / "build/verify/results/FF-SEC-GUARDRAILS").read_text().startswith("pass"))


class AgentConfigTest(Repo):
    def config(self, command):
        return subprocess.run([sys.executable, str(self.repo / "scripts/agent-hooks/agent_config.py"), command],
                              cwd=self.repo, env=self.env, capture_output=True, text=True)

    def test_installed_sandbox_is_strict_and_covers_existing_guardrail_paths(self):
        sandbox = json.loads((self.repo / ".claude/settings.json").read_text())["sandbox"]
        self.assertEqual((sandbox["enabled"], sandbox["failIfUnavailable"], sandbox["allowUnsandboxedCommands"]),
                         (True, True, False))
        deny = sandbox["filesystem"]["denyWrite"]
        for path in ("./scripts", "./.claude", "./.github", "./AGENTS.md", "./quality", "./gradle/quality.gradle",
                     "./src/test/java/architecture", "./.git/agent-sessions"):
            self.assertIn(path, deny)
        # Only existing paths: on Linux a denied missing path gets a placeholder file that git add -A could commit.
        self.assertNotIn("./.trivyignore", deny)
        self.assertIn("~/.gradle", sandbox["filesystem"]["allowWrite"])  # language additions merged
        self.assertIn("repo.maven.apache.org", sandbox["network"]["allowedDomains"])
        self.assertEqual(self.config("check").returncode, 0)

    def test_a_new_guardrail_file_needs_a_render(self):
        (self.repo / "src/main/resources").mkdir(parents=True)
        (self.repo / "src/main/resources/archunit.properties").write_text("freeze.store=x\n")
        result = self.config("check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("./src/main/resources/archunit.properties", result.stdout)
        self.assertEqual(self.config("render").returncode, 0)
        self.assertEqual(self.config("check").returncode, 0)

    def test_kiro_gets_sandbox_on_and_a_permission_snippet(self):
        self.assertTrue(json.loads((self.repo / ".kiro/settings/sandbox.json").read_text())["enabled"])
        snippet = (self.repo / ".kiro/settings/guardrails-permissions.yaml").read_text()
        self.assertIn('match: ["scripts/**"]\n    effect: deny', snippet)
        self.assertIn('match: ["quality/**"]\n    effect: ask', snippet)


class IntegrityCiTest(unittest.TestCase):
    """integrity_ci.py against canned GitHub API answers."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="integrity-ci-test-"))
        install(cls.tmp)
        sys.dont_write_bytecode = True  # no caches in the installed developer-only folder
        sys.path.insert(0, str(cls.tmp / "scripts/agent-hooks"))
        import integrity_ci
        cls.ci = integrity_ci
        cls.rules = integrity_ci.load_rules()

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(str(cls.tmp / "scripts/agent-hooks"))
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def answers(self, *commits):
        """commits: (sha, files, verified, reason, committer login)."""
        pages = {"/repos/o/r/pulls/7/commits?per_page=100&page=1": [{"sha": c[0]} for c in commits]}
        for sha, files, verified, reason, login in commits:
            pages[f"/repos/o/r/commits/{sha}"] = {
                "files": files, "committer": {"login": login},
                "commit": {"verification": {"verified": verified, "reason": reason}}}
        return pages.__getitem__

    def problems(self, *commits):
        return self.ci.problems("o/r", "7", self.answers(*commits), {"dev"}, self.rules)

    def test_code_changes_need_no_signature(self):
        self.assertEqual(self.problems(("a1", [{"filename": "src/main/java/A.java"}], False, "unsigned", "x")), [])

    def test_unsigned_change_to_a_developer_only_file_fails(self):
        found = self.problems(("b2", [{"filename": "scripts/verify.sh"}], False, "unsigned", "dev"))
        self.assertEqual(len(found), 1)
        self.assertIn("not verified", found[0])

    def test_owner_signed_change_passes(self):
        self.assertEqual(self.problems(("c3", [{"filename": "scripts/verify.sh"}], True, "valid", "Dev")), [])

    def test_github_signed_web_or_api_commit_does_not_count(self):
        found = self.problems(("d4", [{"filename": ".github/workflows/guardrails.yml"}], True, "valid", "web-flow"))
        self.assertIn("not a code owner", found[0])

    def test_rename_out_of_a_developer_only_folder_counts(self):
        found = self.problems(("e5", [{"filename": "tools/verify.sh", "previous_filename": "scripts/verify.sh"}],
                               False, "unsigned", "dev"))
        self.assertEqual(len(found), 1)

    def test_owners_come_from_codeowners_users(self):
        with tempfile.NamedTemporaryFile("w", suffix="CODEOWNERS", delete=False) as handle:
            handle.write("# owners\n/scripts/ @Dev\n/quality/ @dev @org/architects\n*.md @writer # docs\n")
        try:
            self.assertEqual(self.ci.owners(handle.name), {"dev", "writer"})
        finally:
            os.unlink(handle.name)


class SessionEnvironmentTest(unittest.TestCase):
    """The JVM ignores HTTPS_PROXY; inside Claude Code's sandbox, session-start.sh passes it on to Java."""

    def test_sandbox_proxy_reaches_the_jvm(self):
        with tempfile.TemporaryDirectory() as folder:
            env_file = Path(folder) / "env"
            run(["bash", str(HOOKS / "session-start.sh")], cwd=folder, stdin="",
                env={"PATH": os.environ["PATH"], "CLAUDE_ENV_FILE": str(env_file)})
            script = f'set -u; source {env_file}; source {env_file}; printf %s "${{JAVA_TOOL_OPTIONS:-}}"'
            with_proxy = run(["bash", "-c", script], cwd=folder,
                             env={"PATH": os.environ["PATH"], "HTTPS_PROXY": "http://u:p@localhost:4242/"}).stdout
            self.assertEqual(with_proxy.count("-Dhttps.proxyHost=localhost"), 1)  # once, without credentials
            self.assertIn("-Dhttps.proxyPort=4242", with_proxy)
            without = run(["bash", "-c", script], cwd=folder, env={"PATH": os.environ["PATH"]}).stdout
            self.assertEqual(without, "")


if __name__ == "__main__":
    unittest.main()
