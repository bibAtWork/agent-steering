"""AI-DLC integration (templates/aidlc): one approval for both, FF-SEC-AIDLC, the plugin and its installer.

AI-DLC itself is not run here: the audit trail, memory files and harness data are written as AI-DLC
documents them (knowledge/aidlc-shared/audit-format.md, memory/team.md, tools/data/harness.json).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_guard import ALLOW, ASK, BLOCK, REPO, InstalledRepo, run  # noqa: E402

PLUGIN = REPO / "templates" / "aidlc" / "agent-steering"
AIDLC_INSTALL = REPO / "templates" / "aidlc" / "install.sh"
INTENT = "aidlc/spaces/default/intents/261219-orders"
FEATURE = "src/test/resources/features/orders.feature"
PROPOSED = (f"# AI-DLC: {INTENT} requirements-analysis\n"
            "@proposed @reliability\n"
            "Feature: Orders survive a slow payment provider\n\n"
            "  Scenario: Payment provider times out\n"
            "    Given the payment provider does not respond\n"
            "    When a customer submits an order\n"
            "    Then the order is \"payment pending\"\n")
PROMOTED = PROPOSED.replace("@proposed @reliability", "@reliability")
SCENARIO = {"id": "QA-R9", "title": "Orders stay pending while the provider is down",
            "characteristics": ["Reliability / Fault tolerance"],
            "source": "payment provider", "stimulus": "does not respond", "artifact": "order service",
            "environment": "normal operation", "response": "the order is payment pending",
            "response_measure": "within {payment.pending.max.seconds} s", "fitness_functions": ["FF-FUN-ACCEPTANCE"],
            "gherkin": True, "monitored_by": ["orders_payment_pending_total"]}
PAST = 1_700_000_000  # 2023-11-14: files are older than the approvals below unless a test says otherwise


def iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class AidlcRepo(InstalledRepo):
    """An installed harness with an AI-DLC workspace as AI-DLC writes it."""

    def setUp(self):
        shutil.rmtree(self.repo / "aidlc", ignore_errors=True)
        shutil.rmtree(self.repo / ".aidlc-plugins", ignore_errors=True)
        (self.repo / FEATURE).unlink(missing_ok=True)
        for name in ("quality/attributes.yaml", "quality/thresholds.properties"):
            if not hasattr(self, "saved"):
                self.saved = {}
            self.saved.setdefault(name, (self.repo / name).read_text())
            (self.repo / name).write_text(self.saved[name])
        memory = self.repo / "aidlc/spaces/default/memory"
        memory.mkdir(parents=True)
        (memory / "org.md").write_text("# Org\n\n## Testing Posture\n\n- **Methodology**: test-after\n")
        (memory / "team.md").write_text("# Team-Level Rules\n\n## Testing Posture\n\n"
                                        "<!-- Affirmed during practices-discovery. -->\n\n## Guard Policy\n")
        (self.repo / INTENT / "audit").mkdir(parents=True)
        data = self.repo / ".claude/tools/data"
        data.mkdir(parents=True, exist_ok=True)
        self.harness = data / "harness.json"
        self.harness_text = self.harness.read_text() if self.harness.exists() else None
        self.harness.write_text(json.dumps({"harness": "claude", "plugins": ["aidlc", "agent-steering"]}))

    def tearDown(self):
        if self.harness_text is None:
            shutil.rmtree(self.repo / ".claude/tools", ignore_errors=True)
        else:
            self.harness.write_text(self.harness_text)

    # ------------------------------------------------------------ fixtures

    def approve(self, stage, when, intent=INTENT, event="GATE_APPROVED"):
        with open(self.repo / intent / "audit" / "host-clone.md", "a", encoding="utf-8") as shard:
            shard.write(f"\n## Gate Approved\n**Timestamp**: {iso(when)}\n**Event**: {event}\n"
                        f"**Stage**: {stage}\n**User Input**: Approve\n**Person Reply**: Approve\n"
                        "**Git Name**: Jane Doe\n\n---\n")

    def write(self, relative, text, mtime=PAST):
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        os.utime(path, (mtime, mtime))
        return path

    def edit(self, relative, old, new, can_ask=True):
        return self.guard("write", {"file_path": str(self.repo / relative), "old_string": old,
                                    "new_string": new}, can_ask, "Edit")

    def proposal(self, stage="nfr-requirements", mtime=PAST, scenario=SCENARIO, thresholds=None):
        import yaml
        folder = f"{INTENT}/construction/orders/{stage}" if stage == "nfr-requirements" \
            else f"{INTENT}/inception/{stage}"
        text = yaml.safe_dump({"attributes": {"REL": [scenario]},
                               "thresholds": thresholds or {"payment.pending.max.seconds": "2"}}, sort_keys=False)
        return self.write(f"{folder}/quality-proposal.yaml", text, mtime)

    def catalogue_with(self, scenario):
        import yaml
        catalogue = yaml.safe_load(self.saved["quality/attributes.yaml"])
        for attribute in catalogue["attributes"]:
            if attribute["id"] == "REL":
                attribute["scenarios"].append(scenario)
        return yaml.safe_dump(catalogue, sort_keys=False)

    def write_catalogue(self, text, can_ask=True):
        return self.guard("write", {"file_path": str(self.repo / "quality/attributes.yaml"), "content": text},
                          can_ask, "Write")

    def check(self):
        result = run([sys.executable, str(self.repo / "scripts/agent-hooks/aidlc_gates.py"), "check", "--result",
                      "build/verify/results/FF-SEC-AIDLC"], cwd=self.repo, check=False)
        recorded = (self.repo / "build/verify/results/FF-SEC-AIDLC").read_text()
        return result, recorded


class OneApprovalTest(AidlcRepo):
    """A person's approval at an AI-DLC stage gate also approves what that stage proposed."""

    def setUp(self):
        super().setUp()
        self.write(f"{INTENT}/inception/requirements-analysis/requirements.md",
                   f"# Requirements\n\nFR1: orders survive a slow provider ({FEATURE})\n")

    def test_without_a_gate_approval_promotion_still_asks(self):
        self.write(FEATURE, PROPOSED)
        self.assertEqual(self.edit(FEATURE, "@proposed @reliability", "@reliability"), ASK)

    def test_gate_approval_promotes_the_feature_without_a_second_prompt(self):
        self.write(FEATURE, PROPOSED)
        self.approve("requirements-analysis", time.time() - 60)
        self.assertEqual(self.edit(FEATURE, "@proposed @reliability", "@reliability"), ALLOW)

    def test_kiro_cannot_ask_but_the_gate_approval_counts(self):
        self.write(FEATURE, PROPOSED)
        self.approve("requirements-analysis", time.time() - 60)
        self.assertEqual(self.edit(FEATURE, "@proposed @reliability", "@reliability", can_ask=False), ALLOW)

    def test_feature_changed_after_the_approval_is_not_approved(self):
        self.write(FEATURE, PROPOSED, mtime=time.time())
        self.approve("requirements-analysis", time.time() - 3600)
        self.assertEqual(self.edit(FEATURE, "@proposed @reliability", "@reliability"), ASK)

    def test_approval_of_another_stage_or_a_rejection_does_not_count(self):
        self.write(FEATURE, PROPOSED)
        self.approve("domain-design", time.time() - 60)
        self.approve("requirements-analysis", time.time() - 60, event="GATE_REJECTED")
        self.assertEqual(self.edit(FEATURE, "@proposed @reliability", "@reliability"), ASK)

    def test_approval_in_another_intent_does_not_count(self):
        other = "aidlc/spaces/default/intents/261218-other"
        (self.repo / other / "audit").mkdir(parents=True)
        self.write(FEATURE, PROPOSED)
        self.approve("requirements-analysis", time.time() - 60, intent=other)
        self.assertEqual(self.edit(FEATURE, "@proposed @reliability", "@reliability"), ASK)

    def test_promotion_may_not_change_anything_else(self):
        self.write(FEATURE, PROPOSED)
        self.approve("requirements-analysis", time.time() - 60)
        changed = PROMOTED.replace('"payment pending"', '"paid"')
        self.assertEqual(self.guard("write", {"file_path": str(self.repo / FEATURE), "content": changed}, True,
                                    "Write"), ASK)
        self.assertEqual(self.guard("write", {"file_path": str(self.repo / FEATURE), "content": PROMOTED}, True,
                                    "Write"), ALLOW)

    def test_feature_the_reviewed_documents_do_not_name_is_not_approved(self):
        self.write(f"{INTENT}/inception/requirements-analysis/requirements.md", "# Requirements\n\nFR1\n")
        self.write(FEATURE, PROPOSED)
        self.approve("requirements-analysis", time.time() - 60)
        self.assertEqual(self.edit(FEATURE, "@proposed @reliability", "@reliability"), ASK)

    def test_feature_without_an_ai_dlc_origin_needs_the_architect(self):
        self.write(FEATURE, PROPOSED.split("\n", 1)[1])
        self.approve("requirements-analysis", time.time() - 60)
        self.assertEqual(self.edit(FEATURE, "@proposed @reliability", "@reliability"), ASK)

    def test_approved_quality_proposal_goes_into_the_catalogue_without_a_second_prompt(self):
        self.proposal()
        self.approve("nfr-requirements", time.time() - 60)
        self.assertEqual(self.write_catalogue(self.catalogue_with(SCENARIO)), ALLOW)
        self.assertEqual(self.write_catalogue(self.catalogue_with(SCENARIO), can_ask=False), ALLOW)

    def test_catalogue_change_beyond_the_proposal_still_asks(self):
        self.proposal()
        self.approve("nfr-requirements", time.time() - 60)
        other = dict(SCENARIO, response_measure="within 10 s")
        self.assertEqual(self.write_catalogue(self.catalogue_with(other)), ASK)
        weakened = self.catalogue_with(SCENARIO).replace("0 secrets found", "at most 3 secrets found")
        self.assertEqual(self.write_catalogue(weakened), ASK)

    def test_proposal_changed_after_the_approval_still_asks(self):
        self.proposal(mtime=time.time())
        self.approve("nfr-requirements", time.time() - 3600)
        self.assertEqual(self.write_catalogue(self.catalogue_with(SCENARIO)), ASK)

    def test_approved_threshold_is_appended_without_a_second_prompt(self):
        self.proposal()
        self.approve("nfr-requirements", time.time() - 60)
        thresholds = self.repo / "quality/thresholds.properties"
        current = thresholds.read_text()
        appended = current + "\n# Decided at the AI-DLC nfr-requirements gate of 261219-orders\n" \
                             "payment.pending.max.seconds=2\n"
        self.assertEqual(self.guard("write", {"file_path": str(thresholds), "content": appended}, True, "Write"),
                         ALLOW)
        other_value = current + "payment.pending.max.seconds=20\n"
        self.assertEqual(self.guard("write", {"file_path": str(thresholds), "content": other_value}, True,
                                    "Write"), ASK)
        first = current.splitlines()[0] if current.strip() else ""
        rewritten = current.replace(first, "# rewritten", 1) + "payment.pending.max.seconds=2\n"
        self.assertEqual(self.guard("write", {"file_path": str(thresholds), "content": rewritten}, True, "Write"),
                         ASK)

    def test_agent_cannot_write_the_audit_trail_or_the_plugin(self):
        shard = self.repo / INTENT / "audit" / "host-clone.md"
        self.assertEqual(self.guard("write", {"file_path": str(shard), "content": "x"}, True, "Write"), BLOCK)
        plugin = self.repo / ".aidlc-plugins/agent-steering/memory/rules.md"
        self.assertEqual(self.guard("write", {"file_path": str(plugin), "content": "x"}, True, "Write"), BLOCK)
        self.assertEqual(self.guard("shell", {"command": f"echo x >> {INTENT}/audit/host-clone.md"}, True, "Bash"),
                         BLOCK)


class AidlcCheckTest(AidlcRepo):
    """FF-SEC-AIDLC: AI-DLC runs inside the harness rules."""

    def setUp(self):
        super().setUp()
        (self.repo / "aidlc/spaces/default/memory/team.md").write_text(
            "# Team-Level Rules\n\n## Testing Posture\n\n- **Methodology**: bdd\n- **Ordering**: scenario first\n")

    def test_without_ai_dlc_the_check_is_skipped(self):
        shutil.rmtree(self.repo / "aidlc")
        result, recorded = self.check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(recorded.startswith("skipped"), recorded)

    def test_test_first_posture_and_selected_plugin_pass(self):
        result, recorded = self.check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(recorded.startswith("pass"), recorded)

    def test_tests_after_the_code_fail(self):
        (self.repo / "aidlc/spaces/default/memory/team.md").write_text("# Team\n\n## Testing Posture\n\n<!-- x -->\n")
        result, recorded = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("test-after", recorded)
        (self.repo / "aidlc/spaces/default/memory/project.md").write_text(
            "## Testing Posture\n\n- **Methodology**: tdd\n")
        self.assertEqual(self.check()[0].returncode, 0)

    def test_plugin_must_be_selected(self):
        self.harness.write_text(json.dumps({"plugins": ["aidlc"]}))
        result, recorded = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("agent-steering", recorded)

    def test_promoted_feature_needs_the_gate_approval_in_the_audit(self):
        self.write(FEATURE, PROMOTED)
        result, recorded = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("orders.feature", recorded)
        self.approve("requirements-analysis", PAST + 60)
        self.assertEqual(self.check()[0].returncode, 0)

    def test_registered_and_run_by_verify(self):
        self.assertIn("FF-SEC-AIDLC", (self.repo / "scripts/checks.txt").read_text())
        self.assertIn("FF-SEC-AIDLC", (self.repo / "quality/attributes.yaml").read_text())
        self.assertIn("scripts/agent-hooks/aidlc_gates.py check", (self.repo / "scripts/verify.sh").read_text())
        owners = (self.repo / ".github/CODEOWNERS").read_text()
        self.assertIn("/aidlc/spaces/*/memory/ @owner", owners)
        self.assertIn("/.aidlc-plugins/ @owner", owners)


class AidlcInstallTest(AidlcRepo):
    def test_installs_the_plugin_and_a_test_first_posture(self):
        result = run(["bash", str(AIDLC_INSTALL), str(self.repo)], cwd=REPO, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.repo / ".aidlc-plugins/agent-steering/.aidlc-plugin/plugin.json").is_file())
        team = (self.repo / "aidlc/spaces/default/memory/team.md").read_text()
        self.assertRegex(team, r"## Testing Posture\n+- \*\*Methodology\*\*: bdd\n- \*\*Ordering\*\*: ")
        self.assertIn("## Guard Policy", team, "the rest of team.md is kept")
        self.assertIn("aidlc plugin build", result.stdout, "prints the steps AI-DLC's own tools do")
        self.assertIn(".aidlc-plugins", (self.repo / ".claude/settings.json").read_text(), "sandbox re-rendered")
        again = run(["bash", str(AIDLC_INSTALL), str(self.repo)], cwd=REPO, check=False)
        self.assertNotEqual(again.returncode, 0, "refuses to overwrite")

    def test_team_posture_set_by_the_team_is_kept(self):
        team = self.repo / "aidlc/spaces/default/memory/team.md"
        team.write_text("## Testing Posture\n\n- **Methodology**: tdd\n")
        run(["bash", str(AIDLC_INSTALL), str(self.repo)], cwd=REPO)
        self.assertIn("**Methodology**: tdd", team.read_text())
        self.assertNotIn("bdd", team.read_text())

    def test_needs_ai_dlc_and_the_harness(self):
        shutil.rmtree(self.repo / "aidlc")
        result = run(["bash", str(AIDLC_INSTALL), str(self.repo)], cwd=REPO, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("aidlc config", result.stderr)


class AidlcSensorTest(AidlcRepo):
    """The plugin's gate sensors relay scripts/agent-hooks/aidlc_sensor.py: AI-DLC's verdict line, exit 0."""

    def sensor(self, name, output_path=""):
        result = run([sys.executable, str(self.repo / "scripts/agent-hooks/aidlc_sensor.py"), name, "--stage", "x",
                      "--output-path", output_path], cwd=self.repo, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(verdict["findings_count"], len(verdict["findings"]))
        return verdict

    def test_quality_proposal_that_fits_the_catalogue_passes(self):
        self.write(FEATURE, PROPOSED.replace("  Scenario:", "  @QA-R9\n  Scenario:")
                   .replace('"payment pending"', '"payment pending" within 2 s'))
        path = self.proposal()
        self.assertTrue(self.sensor("quality-proposal", str(path.parent / "x.md"))["pass"])

    def test_quality_proposal_breaking_the_catalogue_rules_fails(self):
        path = self.proposal(scenario=dict(SCENARIO, response_measure="within 5 s"))
        verdict = self.sensor("quality-proposal", str(path.parent / "x.md"))
        self.assertFalse(verdict["pass"])
        self.assertIn("hard-coded number", " ".join(verdict["findings"]))
        unknown = self.write(f"{INTENT}/construction/orders/nfr-requirements/quality-proposal.yaml",
                             "attributes:\n  XYZ: []\n")
        self.assertIn("XYZ", " ".join(self.sensor("quality-proposal", str(unknown))["findings"]))

    def test_architecture_sensor_is_the_arc42_check(self):
        self.assertTrue(self.sensor("architecture")["pass"])
        doc = self.repo / "docs/architecture/arc42.md"
        text = doc.read_text()
        try:
            doc.unlink()
            verdict = self.sensor("architecture")
            self.assertFalse(verdict["pass"])
            self.assertIn("arc42.md", " ".join(verdict["findings"]))
        finally:
            doc.write_text(text)

    def test_verify_sensor_runs_once_per_working_tree_state(self):
        verify = self.repo / "scripts/verify.sh"
        original = verify.read_text()
        counter = self.repo / "build/verify-runs"
        counter.unlink(missing_ok=True)
        try:
            verify.write_text("#!/usr/bin/env bash\necho run >> build/verify-runs\n"
                              "echo 'FAIL QA-S1 secrets'; exit 1\n")
            first = self.sensor("verify", "summary.md")
            self.assertFalse(first["pass"])
            self.assertIn("FAIL QA-S1 secrets", first["findings"])
            self.assertEqual(self.sensor("verify", "test-results.md"), first)
            self.assertEqual(counter.read_text().count("run"), 1, "a second deliverable reuses the verdict")
            (self.repo / "src/changed.txt").parent.mkdir(exist_ok=True)
            (self.repo / "src/changed.txt").write_text("changed")
            self.sensor("verify", "summary.md")
            self.assertEqual(counter.read_text().count("run"), 2, "a changed tree runs verify again")
        finally:
            verify.write_text(original)
            (self.repo / "src/changed.txt").unlink(missing_ok=True)

    @unittest.skipUnless(shutil.which("bun"), "bun is not installed")
    def test_typescript_worker_relays_the_verdict_and_never_passes_without_one(self):
        worker = PLUGIN / "tools" / "aidlc-sensor-steering-architecture.ts"
        result = run(["bun", str(worker), "--stage", "domain-design", "--output-path", "x.md"], cwd=self.repo)
        self.assertTrue(json.loads(result.stdout)["pass"], result.stdout)
        sensor = self.repo / "scripts/agent-hooks/aidlc_sensor.py"
        original = sensor.read_text()
        try:
            sensor.write_text("import sys\nsys.exit(3)\n")
            verdict = json.loads(run(["bun", str(worker), "--output-path", "x.md"], cwd=self.repo).stdout)
            self.assertFalse(verdict["pass"])
            self.assertEqual(verdict["findings_count"], 1)
        finally:
            sensor.write_text(original)


# AI-DLC's validator (aidlc plugin validate) is not run here; these are the rules it documents
# (docs/reference/18-plugin-mechanism.md, 07-sensor-system.md).
CORE_STAGES = {
    "initialization": {"workspace-scaffold", "workspace-detection", "state-init"},
    "inception": {"reverse-engineering", "practices-discovery", "requirements-analysis", "user-stories",
                  "refined-mockups", "domain-design", "units-generation", "contract-design", "delivery-planning"},
    "construction": {"functional-design", "nfr-requirements", "nfr-design", "infrastructure-design",
                     "code-generation", "build-and-test", "ci-pipeline"},
}
CONTRIBUTES = {"stages": "stages/", "agents": "agents/", "scopes": "scopes/", "sensors": "sensors/",
               "knowledge": "knowledge/", "tools": "tools/", "overlays": "contributions/", "memory": "memory/"}
ANCHOR = re.compile(r"^(after-step:\d+|before-step:\d+|end-of-steps|in:.+|end-of-body)$")


def front_matter(path):
    import yaml
    text = path.read_text()
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    assert match, f"{path}: no front matter"
    return yaml.safe_load(match.group(1)), match.group(2)


class AidlcPluginTest(unittest.TestCase):
    def test_manifest(self):
        manifest = json.loads((PLUGIN / ".aidlc-plugin/plugin.json").read_text())
        self.assertEqual(manifest["name"], PLUGIN.name)
        self.assertNotRegex(manifest["name"], r"^(core|aidlc|aidlc-.*)$")
        self.assertRegex(manifest["version"], r"^\d+\.\d+\.\d+$")
        self.assertIn(manifest["dependencies"][0].split("@")[0], ("core",))
        block = manifest["aidlc"]
        self.assertLessEqual(set(block), {"marketplace", "rulesLevel", "contributes"})
        self.assertIn(block["rulesLevel"], ("org", "team", "project"))
        for key, value in block["contributes"].items():
            self.assertEqual(CONTRIBUTES[key], value)
            self.assertTrue((PLUGIN / value).is_dir(), value)

    def test_sensors_have_their_worker(self):
        sensors = sorted((PLUGIN / "sensors").glob("*.md"))
        self.assertTrue(sensors)
        for manifest in sensors:
            fields, _ = front_matter(manifest)
            self.assertRegex(manifest.name, r"^aidlc-[a-z][a-z0-9-]*\.md$")
            self.assertEqual(fields["id"], manifest.name[len("aidlc-"):-3])
            self.assertEqual(fields["kind"], "deterministic")
            self.assertEqual(fields["fire_on"], "gate")
            self.assertEqual(fields["default_severity"], "blocking")
            self.assertTrue(fields["description"])
            worker = f"aidlc-sensor-{fields['id']}.ts"
            self.assertIn(worker, fields["command"].split()[-1])
            self.assertTrue((PLUGIN / "tools" / worker).is_file(), worker)

    def test_contributions_extend_core_stages_with_known_sensors(self):
        sensors = {path.name[len("aidlc-"):-3] for path in (PLUGIN / "sensors").glob("*.md")}
        contributions = sorted((PLUGIN / "contributions").glob("*/*.md"))
        self.assertTrue(contributions)
        for path in contributions:
            fields, body = front_matter(path)
            self.assertIn(fields["target"], CORE_STAGES[path.parent.name], path)
            self.assertEqual(path.stem, fields["target"])
            self.assertEqual(fields["plugin"], PLUGIN.name)
            for sensor in (fields.get("adds") or {}).get("sensors", []):
                self.assertIn(sensor, sensors)
            for fragment in fields["fragments"]:
                self.assertRegex(fragment["anchor"], ANCHOR)
                self.assertIn(f"## fragment: {fragment['anchor']}\n", body)

    def test_rules_ship_no_lock(self):
        rules = (PLUGIN / "memory/rules.md").read_text()
        self.assertNotIn("## Guard Policy", rules)
        self.assertNotRegex(rules, r"\*\*(Mode|Methodology|Ordering)\*\*\s*:")
        for word in ("express", "verify.sh", "@proposed", "docs/architecture"):
            self.assertIn(word, rules)

    def test_rules_keep_a_piece_of_work_to_its_increment(self):
        rules = " ".join((PLUGIN / "memory/rules.md").read_text().split())
        self.assertIn("## Only the increment goes through AI-DLC", rules)
        self.assertIn("start separate work", rules)
        self.assertIn("list no earlier unit", rules)

    def test_workers_print_the_sensor_verdict(self):
        for worker in (PLUGIN / "tools").glob("aidlc-sensor-*.ts"):
            text = worker.read_text()
            self.assertIn("export function main(argv", text)
            self.assertIn("import.meta.main", text)
            self.assertIn("findings_count", text)


if __name__ == "__main__":
    unittest.main()
