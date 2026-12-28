"""Antigravity run_workflow orchestrator for gated OCI Cloud Lab phase builds.

How to run:
  Invoke via Antigravity's `run_workflow` tool with:
    ScriptPath: "<workspace>/scripts/build_and_review.py"
    Args:
      {
        "phase": 1,                # 1 | 2 | 3 | 4
        "task": "",                # optional extra focus/instructions for this phase
        "max_revisions": 2,        # default 2 (up to 3 total attempts)
        "max_tokens": 4000000,     # budget cap
        "max_seconds": 1800        # wall-clock cap (30 min)
      }

Note: `run_workflow` scripts run in an isolated Python runtime where local modules
are NOT importable. All checks invoke standalone CLI scripts via subprocess.
"""

import datetime
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = (Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()).resolve()
SPEC_PATH = ROOT / "docs" / "PROJECT_SPEC.md"
ARCH_PATH = ROOT / "docs" / "ARCHITECTURE.md"
AGENTS_PATH = ROOT / "AGENTS.md"
SKILL_PATH = ROOT / ".agents" / "skills" / "oci-lab-builder" / "SKILL.md"
REVIEWS_DIR = ROOT / "docs" / "reviews"
VALIDATOR_SCRIPT = ROOT / "scripts" / "validate_infra.py"

cfg = args if isinstance(args, dict) else {}
PHASE = int(cfg.get("phase", 1))
TASK_NOTE = str(cfg.get("task") or "").strip()
MAX_REVISIONS = int(cfg.get("max_revisions", 2))
MAX_TOKENS = int(cfg.get("max_tokens", 4_000_000))
MAX_SECONDS = int(cfg.get("max_seconds", 1800))

_UTF8_ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}

PHASE_SUMMARIES = {
    1: "Phase 1 — Terraform Foundation, IAM (Dynamic Group + Instance Principal), Object Storage (remote state + 30d lifecycle), and VCN/NSGs.",
    2: "Phase 2 — Compute (E2.1.Micro bastion + A1.Flex private), 10 Mbps Flexible LB (TLS), Ansible ProxyJump, swapfile, additive firewall, Alloy & node_exporter on both hosts.",
    3: "Phase 3 — ARM64 Docker Compose observability stack (Demo App, Prometheus, cAdvisor, Loki, Alloy, private Grafana), alert rules, and keyless Instance Principal backup script.",
    4: "Phase 4 — A1-safe reproducibility documentation, finalized README.md, postmortem-example.md, and screenshot checklist.",
}


def _find_python():
    candidates = [
        sys.executable,
        shutil.which("py"),
        shutil.which("python"),
        shutil.which("python3"),
    ]
    for cand in candidates:
        if not cand or "windowsapps\\python" in cand.lower() or "windowsapps/python" in cand.lower():
            continue
        if not Path(cand).exists():
            continue
        try:
            probe = subprocess.run(
                [cand, "--version"],
                capture_output=True,
                text=True,
                env=_UTF8_ENV,
                timeout=10,
            )
            if probe.returncode == 0:
                return cand
        except Exception:
            continue
    raise RuntimeError(f"No working Python interpreter found. Checked: {candidates}")


PYTHON_BIN = _find_python()


def _run_validator(phase_num=None):
    cli_args = [PYTHON_BIN, str(VALIDATOR_SCRIPT), "--json", "--compact"]
    if phase_num is not None:
        cli_args.extend(["--phase", str(phase_num)])
    proc = subprocess.run(
        cli_args,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_UTF8_ENV,
    )
    try:
        parsed = json.loads(proc.stdout.strip()) if proc.stdout.strip() else {}
    except Exception:
        parsed = {"passed": False, "errors": [proc.stdout.strip() or proc.stderr.strip()]}
    return proc.returncode, parsed


def _write_text(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


BUILDER_SCHEMA = {
    "type": "object",
    "required": ["phase", "files_changed", "summary", "assumptions_or_gaps"],
    "properties": {
        "phase": {"type": "integer"},
        "files_changed": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
        "assumptions_or_gaps": {"type": "array", "items": {"type": "string"}},
    },
}

FRESH_REVIEWER_SCHEMA = {
    "type": "object",
    "required": ["passed", "summary", "issues"],
    "properties": {
        "passed": {"type": "boolean"},
        "summary": {"type": "string"},
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["severity", "file", "finding", "fix"],
                "properties": {
                    "severity": {"type": "string", "enum": ["critical", "major", "minor"]},
                    "file": {"type": "string"},
                    "finding": {"type": "string"},
                    "fix": {"type": "string"},
                },
            },
        },
    },
}


def _format_review_md(phase_num, builder_res, g1_res, g2_res, revisions_used):
    lines = [
        f"# Phase {phase_num} Review — PASS",
        "",
        f"- **Date:** {datetime.date.today().isoformat()}",
        f"- **Scope:** {PHASE_SUMMARIES.get(phase_num, f'Phase {phase_num}')}",
        f"- **Revisions used:** {revisions_used} / {MAX_REVISIONS}",
        f"- **Gate 1 (validate_infra.py):** {'PASS' if g1_res.get('passed') else 'FAIL'} "
        f"(checked {g1_res.get('checked_files', '?')} files)",
        f"- **Gate 2 (Fresh Reviewer):** {'PASS' if g2_res.get('passed') else 'FAIL'} — {g2_res.get('summary', '')}",
        "",
        "## Builder Summary",
        builder_res.get("summary", ""),
        "",
        "## Files Changed",
    ]
    for f in builder_res.get("files_changed", []):
        lines.append(f"- `{f}`")

    gaps = builder_res.get("assumptions_or_gaps", [])
    if gaps:
        lines.extend(["", "## Assumptions / Manual Cloud Shell Follow-Ups"])
        for g in gaps:
            lines.append(f"- {g}")

    warnings = g1_res.get("warnings", [])
    if warnings:
        lines.extend(["", "## Gate 1 Non-Blocking Warnings"])
        for w in warnings:
            lines.append(f"- {w}")

    minors = [i for i in g2_res.get("issues", []) if i.get("severity") == "minor"]
    if minors:
        lines.extend(["", "## Gate 2 Minor Notes"])
        for i in minors:
            lines.append(f"- **`{i['file']}`**: {i['finding']} (Suggested: {i['fix']})")

    return "\n".join(lines) + "\n"


def _format_failed_md(phase_num, attempts_log):
    lines = [
        f"# FAILED REVIEW — Phase {phase_num}",
        "",
        f"Gate 1 or Gate 2 did not pass within {MAX_REVISIONS} revision(s).",
        "",
    ]
    for idx, rec in enumerate(attempts_log, start=1):
        lines.extend([
            f"## Attempt {idx}",
            "```json",
            json.dumps(rec, indent=2),
            "```",
            "",
        ])
    return "\n".join(lines)


async def main():
    if PHASE not in (1, 2, 3, 4):
        raise ValueError(f"Unsupported phase: {PHASE}. Must be 1, 2, 3, or 4.")

    REVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    pass_path = REVIEWS_DIR / f"phase_{PHASE}_review.md"
    fail_path = REVIEWS_DIR / "FAILED_REVIEW.md"

    # Pre-flight: verify PROJECT_SPEC.md integrity
    rc_pre, pre_res = _run_validator(None)
    if not pre_res.get("spec_hash_ok", False):
        raise RuntimeError(f"Pre-flight spec hash check failed: {pre_res.get('errors')}")

    attempts_log = []
    feedback_text = ""

    # Stateful Builder handle: keeps warm context across revisions so it does NOT
    # re-read specs/files from scratch on every retry (cuts revision tokens ~50%+
    # with equal or better fix accuracy). Gate 2 Fresh Reviewer stays strictly fresh.
    builder_standing = (
        f"You are the Builder agent for {PHASE_SUMMARIES[PHASE]}, operating inside a strict fence.\n"
        f"Workspace efficiency: `AGENTS.md` is already auto-injected — do NOT call `read_file` on it. "
        f"Batch independent `read_file` calls in 1 parallel turn and independent edits in 1 parallel turn. "
        f"Use `edit_file` for targeted fixes. Only call `search_web` if an OCI/provider detail is genuinely "
        f"uncertain and not already covered in `docs/PROJECT_SPEC.md` or `docs/ARCHITECTURE.md`.\n"
        f"Rules:\n"
        f"1. On your first turn, read `{SKILL_PATH.relative_to(ROOT).as_posix()}`, "
        f"`{SPEC_PATH.relative_to(ROOT).as_posix()}`, and `{ARCH_PATH.relative_to(ROOT).as_posix()}` "
        f"together in parallel.\n"
        f"2. NEVER edit `docs/PROJECT_SPEC.md` or `.agents/spec.sha256`, and NEVER pass override flags.\n"
        f"3. Stay strictly inside Always Free limits in `ap-singapore-1`, use keyless Instance Principal backups, "
        f"Grafana Alloy (not Promtail), additive firewalls (never flush iptables/nftables), private Grafana "
        f"(`127.0.0.1:3000`), and never write real secrets or keys.\n"
        f"4. Verify with `py scripts/validate_infra.py --phase {PHASE} --json --compact` before calling `finish`."
    )
    builder = agent(builder_standing, schema=BUILDER_SCHEMA, role=f"Builder P{PHASE}")

    try:
        for attempt in range(MAX_REVISIONS + 1):
            extra_task = f"\nExtra task note: {TASK_NOTE}\n" if TASK_NOTE else ""
            if attempt == 0:
                builder_prompt = (
                    f"Attempt 1: Build/update all artifacts required for Phase {PHASE}."
                    f"{extra_task}\n"
                    f"Call `finish` with phase, files_changed, summary, and assumptions_or_gaps."
                )
            else:
                builder_prompt = (
                    f"Attempt {attempt + 1} (REVISION REQUIRED): You already have the spec and files in context. "
                    f"Fix ALL blocking issues below using targeted `edit_file` calls without re-reading unchanged files "
                    f"or violating Always Free quotas / workspace fences:\n{feedback_text}\n"
                    f"Re-run `py scripts/validate_infra.py --phase {PHASE} --json --compact` and call `finish`."
                )

            builder_res = await builder(builder_prompt, schema=BUILDER_SCHEMA)

            # Gate 1: Deterministic validator
            rc1, g1_res = _run_validator(PHASE)
            if rc1 != 0 or not g1_res.get("passed"):
                errs = g1_res.get("errors", ["Gate 1 validation failed"])
                attempts_log.append({"attempt": attempt + 1, "stage": "gate1", "errors": errs, "result": g1_res})
                feedback_text = json.dumps(errs, indent=2)
                continue

            # Gate 2: Fresh Reviewer (strictly zero builder history, full model quality)
            reviewer_prompt = (
                f"Fresh Review — Phase {PHASE} (attempt {attempt + 1})\n\n"
                f"You are an independent Fresh Reviewer with zero builder history.\n"
                f"Read `docs/PROJECT_SPEC.md`, `docs/ARCHITECTURE.md`, and the files listed below in ONE "
                f"parallel turn (`AGENTS.md` is already auto-injected — do NOT call `read_file` on it). "
                f"Only call `search_web` if an OCI/provider detail is genuinely uncertain:\n"
                f"{json.dumps(builder_res.get('files_changed', []), indent=2)}\n\n"
                f"Gate 1 warnings:\n{json.dumps(g1_res.get('warnings', []), separators=(',', ':'))}\n\n"
                f"Builder assumptions/gaps:\n{json.dumps(builder_res.get('assumptions_or_gaps', []), separators=(',', ':'))}\n\n"
                f"Audit strictly for:\n"
                f"- Always Free compliance (ap-singapore-1, A1 <= 2 OCPU/12GB, LB <= 10 Mbps, <= 200 GB storage, 30d lifecycle)\n"
                f"- Security (no 0.0.0.0/0 SSH/Grafana, TLS LB, private Grafana, least-privilege IAM Instance Principal, zero secrets)\n"
                f"- Operational safety (Bastion swapfile, additive firewall, Alloy not Promtail, pinned ARM64 tags, A1-safe Phase 4)\n"
                f"- Consistency with docs/PROJECT_SPEC.md and docs/ARCHITECTURE.md\n\n"
                f"Classify every finding as critical, major, or minor. Set passed=false if any critical or major issue exists."
            )

            g2_res = await agent(
                reviewer_prompt,
                schema=FRESH_REVIEWER_SCHEMA,
                role=f"Fresh Reviewer P{PHASE} #{attempt + 1}",
            )

            blocking = [
                i for i in g2_res.get("issues", []) if i.get("severity") in ("critical", "major")
            ]
            if not g2_res.get("passed") or blocking:
                attempts_log.append({
                    "attempt": attempt + 1,
                    "stage": "gate2",
                    "summary": g2_res.get("summary", ""),
                    "blocking_issues": blocking,
                })
                feedback_text = json.dumps(blocking or [g2_res.get("summary", "Reviewer rejected")], indent=2)
                continue

            # Both gates passed!
            _write_text(pass_path, _format_review_md(PHASE, builder_res, g1_res, g2_res, attempt))
            if fail_path.exists():
                fail_path.unlink(missing_ok=True)
            log(f"Phase {PHASE} PASSED Gate 1 & Gate 2 -> {pass_path.relative_to(ROOT).as_posix()}")
            return {"status": "PASS", "phase": PHASE, "review_file": pass_path.relative_to(ROOT).as_posix()}

        _write_text(fail_path, _format_failed_md(PHASE, attempts_log))
        log(f"Phase {PHASE} FAILED after {MAX_REVISIONS} revisions -> {fail_path.relative_to(ROOT).as_posix()}")
        return {"status": "FAIL", "phase": PHASE, "failed_file": fail_path.relative_to(ROOT).as_posix()}
    finally:
        del builder


async def _run_with_budget(scope):
    res = await main()
    log("Workflow tokens used:", tokens_used(scope))
    return res


MAX_AGENTS = max(10, (MAX_REVISIONS + 1) * 2)
phase(f"OCI Lab Phase {PHASE}")
result = await with_budget(
    _run_with_budget,
    max_tokens=MAX_TOKENS,
    max_agents=MAX_AGENTS,
    max_seconds=MAX_SECONDS,
)
print(json.dumps(result, indent=2))
