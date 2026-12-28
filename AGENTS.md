# Hardened & Observed OCI Cloud Lab — Workspace Rules & Fence

This workspace implements a fenced, fact-checked, multi-gate agentic development workflow for building the **Hardened & Observed OCI Cloud Lab** on Oracle Cloud Infrastructure (OCI) Always Free tier.

## Core Goal
Produce a reproducible, hardened, observed, **$0 Always Free** multi-tier Linux infrastructure on Oracle Cloud (`ap-singapore-1`), executed from **OCI Cloud Shell** (0 GB local disk; GitHub Codespaces fallback). The finished repository demonstrates Infrastructure as Code (Terraform), Linux hardening & configuration management (Ansible), network segmentation (VCN + NSGs), observability & alerting (Prometheus, `cAdvisor`, `node_exporter`, Grafana Alloy, Loki, Grafana), and keyless automated backups (OCI Instance Principal + Object Storage).

## Explicit Non-Goals (Do Not Build)
- No paid OCI resources or configurations exceeding Always Free quotas (no Ampere A1 > 2 OCPUs / 12 GB RAM, no > 200 GB combined boot/block storage, no > 10 Mbps Flexible LB, no > 20 GB Object Storage, no Wazuh 5.0).
- No local laptop installations of Terraform, Ansible, OCI CLI, or Docker.
- No hardcoded OCI API keys, SSH private keys, passwords, or Discord/Telegram webhook tokens anywhere in the repository or on VMs.
- No public plain-HTTP Grafana exposure and no Bastion SSH (`22`) or Grafana (`3000`) open to `0.0.0.0/0`.
- No deprecated Promtail configs (use **Grafana Alloy**).

## Hard Fence Rules
1. **`docs/PROJECT_SPEC.md` is READ-ONLY for all agents.**
   - Only the human user may edit `docs/PROJECT_SPEC.md`.
   - Protected by both `.agents/hooks.json` (`PreToolUse` deny hook running `scripts/guard_oci_workspace.py`) and SHA-256 verification (`.agents/spec.sha256`) inside `scripts/validate_infra.py`.
   - Never run `--update-hash`, `--skip-hash`, `--hash-file`, or `--spec-file` unless the user executes them manually.
2. **Always Free & Region Lock (`ap-singapore-1`).**
   - Home region is strictly Singapore (`ap-singapore-1`).
   - Ampere A1 (`VM.Standard.A1.Flex`): max **2 OCPUs / 12 GB RAM** (`1,500 OCPU hrs` & `9,000 GB hrs/month`).
   - Bastion (`VM.Standard.E2.1.Micro`): `1/8 OCPU / 1 GB RAM` with a **1–2 GB swapfile**.
   - Combined boot/block volumes: `<= 200 GB`; Flexible Load Balancer: `10 Mbps` (1 max); Object Storage: `<= 20 GB` combined with a **30-day lifecycle policy**.
3. **Keyless IAM & Secret Hygiene.**
   - Backups authenticate via **OCI Dynamic Group + Instance Principal** (`oci --auth instance_principal`) scoped strictly to `OBJECT_CREATE` / `OBJECT_OVERWRITE` on the backup bucket.
   - Never write `.pem`, `.key`, `id_rsa*`, `id_ed25519*`, `.env*`, or `terraform.tfvars` files, and never embed private key blocks or real webhook URLs/tokens in code or docs.
4. **Safe Host Firewall & A1 Capacity Lock.**
   - Never flush default OCI `iptables`/`nftables` rules (`iptables -F`, `iptables --flush`, `nft flush ruleset`) inside Ansible or scripts — apply additive `firewalld` / `ufw` rules so SSH and iSCSI boot volume traffic stay intact.
   - Never run a blind full `terraform destroy` on the Ampere A1 VM (risks `Out of Host Capacity` on re-apply). Validate destroy/apply strictly with `-target` on non-A1 resources, or verify zero drift via `terraform plan` + Ansible idempotency (`changed=0`).
5. **ARM64 Observability Standard.**
   - Use **Docker Engine + Docker Compose** explicitly on the ARM64 Ampere A1 host with ARM64-native pinned image tags.
   - Deploy **Grafana Alloy** (replacing deprecated Promtail) + **`node_exporter`** on **both** Bastion and A1 hosts, plus **`cAdvisor`** on A1.
   - Bind Grafana to `127.0.0.1:3000` (accessed via SSH tunnel through Bastion) unless fronted by TLS termination on the Flexible LB.

## Layered Review Pipeline
- **Gate 1 (Deterministic):** `scripts/validate_infra.py` checks `docs/PROJECT_SPEC.md` SHA-256 integrity, required core and phase files, Always Free quota & `ap-singapore-1` region locks, NSG exposure (`22` / `3000` to `0.0.0.0/0`), secret/key leaks, destructive firewall flushes, deprecated Promtail/Wazuh images, `:latest` tags, and backup Instance Principal usage.
- **Gate 2 (Fresh Reviewer):** Isolated agent with **zero builder history**, orchestrated by `scripts/build_and_review.py`, reviewing generated phase artifacts against `docs/PROJECT_SPEC.md`, `AGENTS.md`, and `docs/ARCHITECTURE.md`. Max **2 automatic revision rounds**; writes `docs/reviews/phase_<N>_review.md` on pass or `docs/reviews/FAILED_REVIEW.md` on failure.
- **Gate 3 (Human Final Skim & Cloud Shell Apply):** Human reviews the review note, runs `terraform plan` / `ansible-playbook --check` inside OCI Cloud Shell, and performs live cloud applies.

## Escalation Ladder (Weekly Retrospectives)
When the same mistake happens **twice**, log it in `docs/RETRO_LOG.md` and promote the fix to the highest reliable layer:
1. **Can code check it?** Add a deterministic check to `scripts/validate_infra.py`.
2. **Can an example show it?** Add a grounded BAD/GOOD example to `.agents/skills/oci-lab-builder/examples/good_iac_examples.md`.
3. **Otherwise:** Add one concise rule to `AGENTS.md` or the Fresh Reviewer checklist in `scripts/build_and_review.py`.
