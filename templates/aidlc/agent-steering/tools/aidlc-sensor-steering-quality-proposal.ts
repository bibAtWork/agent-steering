// AI-DLC gate sensor "steering-quality-proposal" of the agent-steering plugin. It relays the harness's own check,
// scripts/agent-hooks/aidlc_sensor.py quality-proposal, which prints AI-DLC's verdict line. The dispatcher runs
// this worker in the project folder; without a verdict the gate fails, it never passes.
import { spawnSync } from "node:child_process";

const CHECK = "quality-proposal";

function emit(verdict: { pass: boolean; findings: string[]; findings_count: number }): void {
  process.stdout.write(`${JSON.stringify(verdict)}\n`);
}

export function main(argv: string[]): void {
  const result = spawnSync("python3", ["scripts/agent-hooks/aidlc_sensor.py", CHECK, ...argv], {
    encoding: "utf-8",
    maxBuffer: 64 * 1024 * 1024,
  });
  const lines = (result.stdout ?? "").trim().split("\n");
  const last = lines[lines.length - 1] ?? "";
  try {
    const verdict = JSON.parse(last);
    if (typeof verdict.pass === "boolean") {
      process.stdout.write(`${last}\n`);
      return;
    }
  } catch {
    // no verdict: reported below
  }
  const why = (result.stderr || (result.error ? String(result.error) : "") || last).trim().slice(0, 500);
  emit({ pass: false, findings: [`aidlc_sensor.py ${CHECK} gave no verdict: ${why}`], findings_count: 1 });
}

if (import.meta.main) main(process.argv.slice(2));
