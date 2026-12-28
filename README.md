# Hardened & Observed OCI Cloud Lab

Reproducible, production-style multi-tier Linux infrastructure on **Oracle Cloud Infrastructure (OCI) Always Free**, built with **0 GB local laptop installs** via **OCI Cloud Shell** (GitHub Codespaces fallback) and governed by a fenced, multi-gate agentic development workflow.

## Key Constraints
- **Home Region:** Malaysia West 2 – Kulai (`ap-kulai-2`)
- **Budget:** `$0` Always Free (Ampere A1 max `2 OCPUs / 12 GB RAM`, AMD Micro `1/8 OCPU / 1 GB RAM` + swap, `<= 200 GB` storage, `1 × 10 Mbps` Flexible LB, `<= 20 GB` Object Storage w/ 30-day lifecycle)
- **Local Footprint:** `0 GB` (Terraform, Ansible, OCI CLI run in OCI Cloud Shell)
- **Security Posture:** Keyless IAM (Dynamic Group + Instance Principal), NSG segmentation, Cloud Shell Private Network, SSH `ProxyJump`, additive host firewall, private Grafana (SSH tunnel), TLS Flexible LB

## Tech Stack

| Layer | Tools / Technologies |
| :--- | :--- |
| **Cloud Provider** | OCI Always Free (`ap-kulai-2`), VCN, NSGs, Flexible LB, IAM (Dynamic Group & Instance Principal), Object Storage |
| **Workspace / CLI** | OCI Cloud Shell (Oracle Linux 8, OCI CLI, Git), GitHub Codespaces (fallback) |
| **Compute & OS** | Linux on ARM64 Ampere A1 (`A1.Flex`) & AMD Micro (`E2.1.Micro` + swapfile) |
| **IaC** | Terraform (OCI Provider + S3-compatible Object Storage remote `tfstate`) |
| **Config & Hardening** | Ansible (`ProxyJump`), OpenSSH, `firewalld`/`ufw`, unattended security upgrades |
| **Containers** | Docker Engine + Docker Compose (pinned ARM64-native images) |
| **Observability** | Prometheus, `node_exporter`, `cAdvisor`, Grafana Alloy, Loki, Grafana, Discord/Telegram webhooks |
| **Backups** | Bash + cron/systemd timer + OCI CLI (`--auth instance_principal`) over Service GW |
| **Agentic Guardrails** | Antigravity `PreToolUse` hook, SHA-256 spec lock, Gate 1 Python validator, Gate 2 Fresh Reviewer orchestrator |

## Agentic Development Workflow
This workspace replicates the strict multi-gate workflow designed for high-reliability agentic work:

1. **Read-Only Source of Truth (`docs/PROJECT_SPEC.md`):** Locked by `.agents/hooks.json` (`scripts/guard_oci_workspace.py`) and SHA-256 verified against `.agents/spec.sha256`.
2. **PreToolUse Guard Hook (`.agents/hooks.json`):** Blocks agent writes to `docs/PROJECT_SPEC.md`, `.agents/spec.sha256`, secret/key files (`*.pem`, `*.key`, `id_ed25519*`, `.env*`, `terraform.tfvars`), integrity-override flags (`--update-hash`, `--skip-hash`, etc.), blind `terraform destroy` (without `-target`), and destructive firewall flushes (`iptables -F`, `nft flush ruleset`).
3. **Gate 1 — Deterministic Validator (`scripts/validate_infra.py`):** Checks spec hash integrity, required files per phase, Always Free & `ap-kulai-2` limits, secret leaks, NSG exposure, deprecated Promtail/Wazuh usage, firewall safety, and Instance Principal backup flags.
4. **Gate 2 — Fresh Reviewer (`scripts/build_and_review.py`):** Runs an isolated Reviewer agent (zero builder history) against `docs/PROJECT_SPEC.md`, `AGENTS.md`, and `docs/ARCHITECTURE.md` with up to 2 automatic revision rounds. Emits `docs/reviews/phase_<N>_review.md` on pass or `docs/reviews/FAILED_REVIEW.md` on failure.
5. **Gate 3 — Human Skim & Cloud Shell Apply:** Review the Gate 2 note, run `terraform plan` / `ansible-playbook --check` in OCI Cloud Shell, and apply.

### Running a Phase
Ask Antigravity: *"Run `scripts/build_and_review.py` for Phase 1."*  
Optional `Args`: `{"phase": 1, "task": "...", "max_revisions": 2, "max_tokens": 4000000, "max_seconds": 1800}`

### Editing `docs/PROJECT_SPEC.md` Later
1. Edit `docs/PROJECT_SPEC.md` manually yourself.
2. Run: `py scripts/validate_infra.py --update-hash`

### Weekly Retrospectives
Log recurring mistakes in [docs/RETRO_LOG.md](docs/RETRO_LOG.md) and promote fixes via the Escalation Ladder:
1. Automated check in `scripts/validate_infra.py`
2. Worked example in `.agents/skills/oci-lab-builder/examples/good_iac_examples.md`
3. Concise rule in `AGENTS.md` or the Fresh Reviewer checklist

## Documentation Index
- [AGENTS.md](AGENTS.md) — Workspace rules, hard fences, and layered gates
- [docs/PROJECT_SPEC.md](docs/PROJECT_SPEC.md) — Locked canonical project specification
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Diagram, VCN/CIDR plan, NSG matrix, ports, alerts, IAM design, ADRs
- [docs/RUNBOOK.md](docs/RUNBOOK.md) — Cloud Shell setup, SSH tunnel, fault drills, A1-safe Phase 4 checks
- [docs/RETRO_LOG.md](docs/RETRO_LOG.md) — Weekly retrospective & escalation ladder log
- [docs/postmortem-example.md](docs/postmortem-example.md) — Phase 4 postmortem template
- [.agents/skills/oci-lab-builder/SKILL.md](.agents/skills/oci-lab-builder/SKILL.md) — Agent build & verification skill
- [.agents/skills/oci-lab-builder/examples/good_iac_examples.md](.agents/skills/oci-lab-builder/examples/good_iac_examples.md) — BAD vs GOOD grounded IaC examples

## Quick Start (Gate 1 Baseline Check)
```powershell
py scripts/validate_infra.py --json
```
See [docs/RUNBOOK.md](docs/RUNBOOK.md) for OCI Cloud Shell provisioning and execution steps.
