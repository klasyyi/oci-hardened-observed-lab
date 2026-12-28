# Project Specification — Hardened & Observed OCI Cloud Lab

> **Status:** Locked Canonical Source of Truth (READ-ONLY for agents).  
> **Integrity:** Verified via SHA-256 hash in `.agents/spec.sha256` by `scripts/validate_infra.py`. Only the human user may edit this file and re-run `py scripts/validate_infra.py --update-hash`.

**Subtitle:** 100% Cloud-Native · 0 GB Local Disk · Terraform + Ansible + Prometheus/Loki/Alloy/Grafana on Oracle Cloud Always Free

## Objective
Build a reproducible, production-style multi-tier Linux infrastructure on **Oracle Cloud Always Free** using **OCI Cloud Shell** (zero local laptop installs). The finished repository demonstrates Infrastructure as Code (Terraform), Linux hardening & configuration management (Ansible), network segmentation (VCN + NSGs), observability & automated incident alerting, and keyless automated backups.

## 1. Workspace Constraints & Cloud Limits
- **Zero Local Disk:** Execute all CLI commands, Terraform runs, and Ansible playbooks inside **OCI Cloud Shell** (Oracle Linux 8, 5 GB persistent storage, pre-installed `git`, `python`, `terraform`, `ansible`, `podman`/`docker`, and pre-authenticated OCI CLI). Attach **Cloud Shell Private Network** to reach the VCN bastion privately instead of chasing ephemeral Cloud Shell public IPs.
- **Fallback Workspace:** If Ampere A1 shows `Out of Host Capacity` during provisioning, continue scripting/linting in **GitHub Codespaces** (GitHub Free: 60 hrs/month, 2-core, 15 GB-month storage, $0 spend limit).
- **Home Region:** Malaysia West 2 – Singapore (`ap-singapore-1`).
- **Always Free Compute Budget:**
  - **App / Observability VM:** ARM64 Ampere A1 (`VM.Standard.A1.Flex`), max **2 OCPUs / 12 GB RAM** (`1,500 OCPU hrs` & `9,000 GB hrs/month`).
  - **Bastion / Jump Host:** AMD Micro (`VM.Standard.E2.1.Micro`, `1/8 OCPU`, `1 GB RAM`) configured with a **1–2 GB swapfile** to prevent OOM during unattended upgrades.
- **Always Free Storage & Network Budget:**
  - `200 GB` combined boot/block volumes
  - `5` volume backups
  - `1` Flexible Load Balancer (`10 Mbps`)
  - `20 GB` Object Storage combined after trial (protected with a **30-day Object Lifecycle Policy**)
- **Why Not Wazuh:** Wazuh 5.0 requires 4 CPU / 8 GB RAM minimum (exceeds the 2 OCPU Ampere A1 Always Free limit). Prometheus + `cAdvisor` + `node_exporter` + Grafana Alloy + Loki + Grafana runs cleanly inside 2 OCPUs / 12 GB RAM using ARM64-native container images.

## 2. Target Architecture Components

| Layer | Tooling | Specification |
| :--- | :--- | :--- |
| **IAM & Isolation** | Terraform (`iam.tf`) | Dedicated compartment, **Dynamic Group** matching the Ampere A1 VM, and least-privilege **Policy** (`OBJECT_CREATE` / `OBJECT_OVERWRITE` on backup bucket only). Zero hardcoded API keys on VMs. |
| **Remote State & Storage** | Terraform (`backend.tf`, `storage.tf`) | Versioned OCI Object Storage bucket for S3-compatible remote `terraform.tfstate` (survives Cloud Shell resets & works from Codespaces), plus a dedicated backup bucket with a **30-day lifecycle policy**. |
| **Networking** | Terraform (`network.tf`) | VCN (`10.0.0.0/16`) with public subnet (`10.0.1.0/24`: Load Balancer + Bastion) and private subnet (`10.0.2.0/24`: Ampere A1 host, no public IP), Internet / NAT / Service gateways, strict route tables, NSGs, and Cloud Shell Private Network access. |
| **Compute & Load Balancer** | Terraform (`compute.tf`, `loadbalancer.tf`) | AMD Micro bastion (`E2.1.Micro`) + ARM64 Ampere A1 private host (`A1.Flex`, max 2 OCPU / 12 GB) + Always Free `10 Mbps` Flexible Load Balancer fronting a lightweight demo app over TLS (Grafana remains private via SSH tunnel). |
| **Host Hardening** | Ansible (`playbook-harden.yml`) | SSH key-only authentication, disabled root login, additive non-destructive host firewall rules (`firewalld` / `ufw` — never flush OCI default `iptables`), 1–2 GB swapfile on Bastion, unattended security upgrades, non-root service accounts, and **`node_exporter` + Grafana Alloy** on **both** hosts. |
| **Observability & Alerting** | Docker Engine + Compose (`playbook-observability.yml`) | Explicit **Docker Engine + Docker Compose** runtime on ARM64 A1 with pinned ARM64-native images: **Prometheus** (metrics), **`cAdvisor`** (container metrics), **`node_exporter`** (host metrics), **Grafana Alloy** (log shipping from Bastion & A1 — replaces deprecated Promtail), **Loki** (centralized logs), and **Grafana** (private `127.0.0.1:3000` via SSH tunnel; alert rules for CPU spikes, stopped containers, and repeated failed SSH logins with Discord/Telegram webhook alerting). |
| **Backups** | Cron / systemd timer + Bash (`backup-to-objectstorage.sh`) | Automated config and state backup script authenticating via **OCI Instance Principal** (`oci --auth instance_principal`) and uploading over the **Service Gateway** to the Always Free Object Storage backup bucket. |

## 3. Repository Structure

```text
oci-hardened-observed-lab/
├── AGENTS.md                        # Agentic workflow rules & hard fences
├── README.md                        # Overview, tech stack, Cloud Shell quick start
├── .gitignore                       # Blocks tfstate, tfvars, keys, webhooks, archives
├── .agents/
│   ├── hooks.json                   # PreToolUse guard hook
│   ├── spec.sha256                  # SHA-256 lock of docs/PROJECT_SPEC.md
│   └── skills/
│       └── oci-lab-builder/
│           ├── SKILL.md             # Grounded IaC, hardening & observability runbook
│           └── examples/
│               └── good_iac_examples.md
├── docs/
│   ├── PROJECT_SPEC.md              # Locked canonical specification (READ-ONLY)
│   ├── ARCHITECTURE.md              # Diagrams, CIDR/NSG matrix, ports, alerts, ADRs
│   ├── RUNBOOK.md                   # Cloud Shell setup, SSH tunnel, fault drills
│   ├── RETRO_LOG.md                 # Weekly retro & escalation ladder log
│   ├── postmortem-example.md        # Real misconfiguration/failure debugged & fixed
│   ├── reviews/                     # Gate 2 Fresh Reviewer outputs
│   └── screenshots/                 # Grafana dashboards & webhook alert captures
├── scripts/
│   ├── validate_infra.py            # Gate 1 deterministic validator
│   ├── guard_oci_workspace.py       # PreToolUse hook enforcing workspace fences
│   ├── build_and_review.py          # Multi-gate run_workflow phase orchestrator
│   └── backup-to-objectstorage.sh   # Keyless Instance Principal backup uploader
├── terraform/
│   ├── provider.tf                  # OCI provider & region (ap-singapore-1)
│   ├── backend.tf                   # S3-compatible OCI Object Storage remote state
│   ├── iam.tf                       # Compartment, Dynamic Group, least-privilege policy
│   ├── storage.tf                   # Backup & state buckets + 30-day lifecycle policy
│   ├── variables.tf                 # Compartment, CIDRs, SSH public key inputs
│   ├── network.tf                   # VCN, subnets, gateways, route tables, NSGs
│   ├── compute.tf                   # AMD Micro bastion + Ampere A1 private host
│   ├── loadbalancer.tf              # Always Free 10 Mbps Flexible LB (TLS)
│   └── outputs.tf                   # Public IPs, private IPs, LB endpoint
├── ansible/
│   ├── inventory.ini.tpl            # Generated from Terraform outputs
│   ├── ansible.cfg                  # SSH ProxyJump through bastion host
│   ├── playbook-harden.yml          # Hardening, swapfile, Alloy & node_exporter
│   └── playbook-observability.yml   # Docker Engine/Compose stack & alert configs
└── observability/
    ├── docker-compose.yml           # ARM64 Prometheus, cAdvisor, Loki, Grafana, app
    ├── prometheus.yml               # Scrape configs (node_exporter, cAdvisor)
    ├── loki-config.yml              # Local retention & log ingestion settings
    ├── alloy-config.alloy           # Log forwarding config (Bastion + A1)
    └── grafana/provisioning/        # Dashboards & alert rule definitions
```

## 4. Implementation Milestones

1. **Phase 1 – Terraform Foundation & IAM/Storage (Week 1):** Generate `provider.tf`, `backend.tf`, `iam.tf`, `storage.tf`, `variables.tf`, `network.tf`, and `outputs.tf`. Pass Gate 1 & Gate 2 reviews; validate with `terraform init && terraform plan` inside OCI Cloud Shell.
2. **Phase 2 – Compute, Load Balancer & Ansible Hardening (Week 2):** Add `compute.tf`, `loadbalancer.tf`, `ansible/ansible.cfg`, `ansible/inventory.ini.tpl`, and `ansible/playbook-harden.yml`. Configure SSH `ProxyJump` via Bastion, create 1–2 GB swapfile on `E2.1.Micro`, apply non-destructive firewall hardening, and install `node_exporter` + Grafana Alloy on **both** hosts.
3. **Phase 3 – Observability, Alerting & Keyless Backups (Week 3):** Deploy ARM64 Docker Compose stack (`Demo App`, Prometheus, `cAdvisor`, Loki, Grafana bound to `127.0.0.1:3000`) via `playbook-observability.yml` and `alloy-config.alloy`. Wire Grafana webhook alerting to Discord/Telegram. Configure `scripts/backup-to-objectstorage.sh` via cron/systemd timer using Instance Principal + Service GW and verify a test upload lands in Object Storage. Simulate 3 faults (CPU spike, stopped container, repeated failed SSH logins) and capture evidence.
4. **Phase 4 – Reproducibility & Documentation (Week 4):** Do **not** run a blind full `terraform destroy` on the Ampere A1 instance (risks `Out of Host Capacity`). Instead, verify destroy/apply strictly on non-A1 resources (`terraform destroy -target=...` for networking/LB/bastion) **or** prove zero drift with `terraform plan` (0 changes) plus Ansible idempotency (`changed=0`). Finalize `README.md`, screenshots, and `docs/postmortem-example.md`.
