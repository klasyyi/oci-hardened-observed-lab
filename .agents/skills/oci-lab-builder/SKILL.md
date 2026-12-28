---
name: oci-lab-builder
description: >-
  Build, harden, and validate phase artifacts (Terraform, Ansible, ARM64 Docker
  Compose observability, and keyless Object Storage backup scripts) for the
  Hardened & Observed OCI Cloud Lab in ap-singapore-1 strictly within Always Free
  limits. Use whenever scaffolding, revising, or reviewing any lab phase.
---

# OCI Cloud Lab Builder Procedure

Follow these rules whenever creating or revising files for Phases 1–4.

## Hard Fence Rules
1. Read `docs/PROJECT_SPEC.md` and `docs/ARCHITECTURE.md` in one parallel turn (`AGENTS.md` is already auto-injected).
2. NEVER modify `docs/PROJECT_SPEC.md` or `.agents/spec.sha256`, and NEVER pass `--update-hash`, `--skip-hash`, `--hash-file`, or `--spec-file`.
3. Stay strictly inside **Always Free quotas** in **`ap-singapore-1`**:
   - Ampere A1 (`VM.Standard.A1.Flex`): max `2 OCPUs / 12 GB RAM`.
   - Bastion (`VM.Standard.E2.1.Micro`): `1/8 OCPU / 1 GB RAM` + 1–2 GB swapfile.
   - Combined boot/block volumes: `<= 200 GB`.
   - Flexible Load Balancer: `1` max, `maximum_bandwidth_in_mbps = 10`.
   - Object Storage: `<= 20 GB` combined with a **30-day lifecycle policy**.
4. NEVER write private keys (`.pem`, `.key`, `id_ed25519*`), `.env*`, `terraform.tfvars`, or real Discord/Telegram webhook tokens into any file. Use placeholders or environment variables / Ansible Vault references only.
5. See [good_iac_examples.md](./examples/good_iac_examples.md) for concrete BAD vs GOOD patterns.

## Terraform Conventions (`terraform/`)
- `provider.tf`: pin provider version and default region `ap-singapore-1`.
- `backend.tf`: configure OCI Object Storage S3-compatible remote state for Terraform 1.6+ (`skip_region_validation = true`, `skip_credentials_validation = true`, `skip_metadata_api_check = true`, `skip_requesting_account_id = true`, `skip_s3_checksum = true`, `use_path_style = true`), passing `endpoints.s3` via `-backend-config` at `terraform init`. Do not embed secret keys.
- `iam.tf`: dedicated compartment, Dynamic Group matching the Ampere A1 VM, and least-privilege Object Storage policy (`OBJECT_CREATE`, `OBJECT_OVERWRITE`, `OBJECT_INSPECT` on the single backup bucket only).
- `storage.tf`: versioned `tfstate` bucket + backup bucket with a **30-day auto-delete lifecycle policy**.
- `network.tf`: VCN `10.0.0.0/16`, public subnet `10.0.1.0/24` (IGW), private subnet `10.0.2.0/24` (NAT GW + Service GW), strict NSGs (`nsg-lb`, `nsg-bastion`, `nsg-app`). Never expose TCP `22` or `3000` to `0.0.0.0/0`.
- `compute.tf`: `VM.Standard.E2.1.Micro` bastion + `VM.Standard.A1.Flex` private host (no public IP, no pinned `fault_domain` to improve capacity odds).
- `loadbalancer.tf`: `10 Mbps` Flexible LB with TLS listener forwarding to the private Demo App.
- `outputs.tf`: public/private IPs, LB endpoint, bucket names, and Dynamic Group OCID.

## Ansible Conventions (`ansible/`)
- `ansible.cfg`: SSH `ProxyJump` through the Bastion host, host key checking guidance, and clean defaults.
- `inventory.ini.tpl`: templated from Terraform outputs (never commit rendered `ansible/inventory.ini`).
- `playbook-harden.yml`:
  - Key-only SSH, disable root login (`PermitRootLogin no`), password auth off.
  - Create **1–2 GB swapfile** on `E2.1.Micro` bastion.
  - Manage host firewalls **additively** via `firewalld` or `ufw`. **NEVER** run `iptables -F`, `iptables --flush`, or `nft flush ruleset`.
  - Enable unattended security upgrades and non-root service accounts.
  - Install **`node_exporter`** and **Grafana Alloy** on **both** Bastion and A1 hosts.
- `playbook-observability.yml`: install **Docker Engine + Docker Compose** explicitly on ARM64 A1, template configs from `observability/`, deploy stack idempotently, and wire `scripts/backup-to-objectstorage.sh` into cron/systemd timer.

## Observability Conventions (`observability/`)
- Use **ARM64-native pinned image tags** (avoid `:latest`).
- Use **Grafana Alloy** (`alloy-config.alloy`) — **never** deprecated Promtail.
- Never reference **Wazuh** (exceeds 2 OCPU Always Free limit).
- Include `Demo App`, `Prometheus`, `cAdvisor`, `node_exporter`, `Loki`, and `Grafana`.
- Bind Grafana strictly to `127.0.0.1:3000:3000` (accessed via SSH tunnel through Bastion).
- Provision alert rules for:
  1. CPU spike (`> 85%` for `2m`)
  2. Stopped container (`absent()` / `up == 0` for `1m`)
  3. Repeated failed SSH logins (`>= 5` in `5m` via Loki LogQL)

## Backup Conventions (`scripts/backup-to-objectstorage.sh`)
- Use `set -euo pipefail`.
- Authenticate strictly via **`oci --auth instance_principal`** (or `oci os object put --auth instance_principal`) — zero API keys on disk.
- Upload over the VCN Service Gateway into the lifecycle-managed backup bucket.

## Required Verification Steps
1. Run Gate 1 deterministic validator for the target phase:
   ```powershell
   py scripts/validate_infra.py --phase <N> --json --compact
   ```
   When checking verbose `terraform plan` or `ansible-playbook` output in Cloud Shell, pipe through `py scripts/compact_output.py`.
2. Fix all blocking errors before handing off to Gate 2 (Fresh Reviewer via `scripts/build_and_review.py`).
3. Do **not** run untargeted `terraform destroy` against the Ampere A1 VM.
