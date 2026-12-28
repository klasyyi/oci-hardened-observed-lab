# Architecture Reference — Hardened & Observed OCI Cloud Lab

This document captures the technical blueprint, network segmentation, security matrix, observability alert rules, IAM backup design, and Architecture Decision Records (ADRs) for the `ap-singapore-1` Always Free deployment.

## 1. High-Level Topology

```mermaid
flowchart LR
  Users["Internet Users (HTTPS 443)"]
  CloudShell["OCI Cloud Shell (TF / Ansible / CLI)"]
  Webhooks["Discord / Telegram (Webhooks)"]

  subgraph OCI["OCI Region: ap-singapore-1 (Dedicated Compartment & VCN 10.0.0.0/16)"]
    IGW["Internet Gateway"]
    NAT["NAT Gateway"]
    SGW["Service Gateway"]

    subgraph PubSub["Public Subnet 10.0.1.0/24 (NSG-Locked)"]
      LB["Flexible LB (10 Mbps, TLS)"]
      Bastion["Bastion VM (E2.1.Micro, 1 GB+swap, Alloy, node_exporter)"]
    end

    subgraph PrivSub["Private Subnet 10.0.2.0/24 (No Public IP, NSG-Locked)"]
      DemoApp["Demo App (Docker)"]
      Metrics["Prometheus + cAdvisor + node_exporter"]
      Logs["Loki + Grafana Alloy"]
      Grafana["Grafana (127.0.0.1:3000 via SSH Tunnel)"]
      Backup["Backup Cron (Instance Principal)"]
    end
  end

  IAM["OCI IAM (Dynamic Group + Least-Privilege Policy)"]
  ObjStore["Object Storage (Remote tfstate + 30d Backup Bucket)"]

  Users --> IGW --> LB --> DemoApp
  CloudShell -->|"Private Network / ProxyJump"| Bastion -->|"SSH Tunnel / Ansible"| PrivSub
  CloudShell -.->|"Remote S3 Backend"| ObjStore
  Bastion -->|"Logs & Metrics"| Logs
  Bastion -->|"Host Metrics"| Metrics
  Grafana -->|"Alert Webhooks"| NAT --> Webhooks
  Backup -.->|"Keyless Auth"| IAM
  Backup -->|"Private Upload"| SGW --> ObjStore
```

## 2. VCN CIDR & Route Table Plan

| Component | CIDR / Target | Route Table | Notes |
| :--- | :--- | :--- | :--- |
| **VCN** | `10.0.0.0/16` | — | Dedicated lab VCN in `ap-singapore-1` |
| **Public Subnet** | `10.0.1.0/24` | `rt-public` → `0.0.0.0/0` via **Internet GW** | Hosts Flexible Load Balancer and Bastion VM |
| **Private Subnet** | `10.0.2.0/24` | `rt-private` → `0.0.0.0/0` via **NAT GW**; OCI Services CIDR via **Service GW** | Hosts Ampere A1 VM (no public IP assigned) |
| **Cloud Shell Private Network** | Dedicated ephemeral private IP in VCN / allowed subnet | Uses VCN local routing | Avoids opening Bastion TCP `22` to `0.0.0.0/0` |

## 3. NSG Security Matrix

> Stateful Network Security Groups (NSGs) replace broad subnet-wide Security Lists so rules bind tightly to each role.

| NSG | Direction | Protocol / Port | Source / Destination | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **`nsg-lb`** | Ingress | TCP `443` (and `80` for redirect) | `0.0.0.0/0` | Public HTTPS traffic to Flexible LB (TLS termination) |
| **`nsg-lb`** | Egress | TCP `8080` (or demo app port) | `nsg-app` | Forward decrypted HTTP requests to Demo App on A1 |
| **`nsg-bastion`** | Ingress | TCP `22` | Cloud Shell Private Network / Operator `/32` CIDR | Hardened SSH key-only access (**never `0.0.0.0/0`**) |
| **`nsg-bastion`** | Egress | TCP `22` | `nsg-app` | Ansible `ProxyJump` & SSH tunneling to private A1 |
| **`nsg-bastion`** | Egress | TCP `3100` | `nsg-app` | Grafana Alloy log push to Loki on A1 |
| **`nsg-bastion`** | Egress | TCP `443` | `0.0.0.0/0` | OS security package updates |
| **`nsg-bastion`** | Ingress | TCP `9100` | `nsg-app` | Prometheus scrape of Bastion `node_exporter` |
| **`nsg-app`** | Ingress | TCP `8080` | `nsg-lb` | Demo App traffic strictly from Flexible LB |
| **`nsg-app`** | Ingress | TCP `22` | `nsg-bastion` | Ansible & admin SSH strictly from Bastion |
| **`nsg-app`** | Ingress | TCP `3100` | `nsg-bastion` | Loki ingestion strictly from Bastion Alloy agent |
| **`nsg-app`** | Egress | TCP `9100` | `nsg-bastion` | Prometheus scrape of Bastion `node_exporter` |
| **`nsg-app`** | Egress | TCP `443` | `0.0.0.0/0` (via NAT GW) | Container image pulls, OS updates, Discord/Telegram webhooks |
| **`nsg-app`** | Egress | TCP `443` | All `SIN` / OCI Services (via Service GW) | Private Object Storage backup uploads |

## 4. Host & Container Port Map

| Host | Service | Bind Address / Port | Exposure |
| :--- | :--- | :--- | :--- |
| **Bastion (`E2.1.Micro`)** | OpenSSH (`sshd`) | `0.0.0.0:22` | NSG-restricted (key-only, no root login) |
| **Bastion (`E2.1.Micro`)** | `node_exporter` | `:9100` | Private VCN (`nsg-app` scrape only) |
| **Bastion (`E2.1.Micro`)** | Grafana Alloy | `127.0.0.1:12345` | Local diagnostics; pushes logs to A1 `:3100` |
| **Ampere A1 (`A1.Flex`)** | Demo App | `:8080` | Private VCN (`nsg-lb` only) |
| **Ampere A1 (`A1.Flex`)** | Prometheus | `127.0.0.1:9090` | Localhost / SSH tunnel only |
| **Ampere A1 (`A1.Flex`)** | Loki | `:3100` | Private VCN (`nsg-bastion` + Docker net) |
| **Ampere A1 (`A1.Flex`)** | Grafana | `127.0.0.1:3000` | **Private — SSH tunnel only** (never plain HTTP public) |
| **Ampere A1 (`A1.Flex`)** | `node_exporter` | `127.0.0.1:9100` / Docker net | Scraped by Prometheus |
| **Ampere A1 (`A1.Flex`)** | `cAdvisor` | `127.0.0.1:8081` / Docker net | Scraped by Prometheus |
| **Ampere A1 (`A1.Flex`)** | Grafana Alloy | `127.0.0.1:12345` | Localhost; ships A1 `journald` logs to Loki |

## 5. Observability & Alert Rules Matrix

| Alert Name | Data Source | Condition / Query Logic | Threshold & Duration | Notification Target |
| :--- | :--- | :--- | :--- | :--- |
| **HighCPUUsage** | Prometheus (`node_exporter`) | `100 - (avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)` | `> 85%` for `2m` | Discord / Telegram webhook |
| **ContainerDown** | Prometheus (`cAdvisor` / `up`) | `absent(container_last_seen{name="demo-app"})` or `up == 0` | Missing / down for `1m` | Discord / Telegram webhook |
| **RepeatedSSHFailures** | Loki (`Alloy` → `journald` `sshd`) | `sum by (host) (count_over_time({unit="ssh.service"} \|~ "Failed password\|Invalid user" [5m]))` | `>= 5` events in `5m` | Discord / Telegram webhook |

*(Adjust systemd unit label to `sshd.service` on Oracle Linux vs `ssh.service` on Ubuntu.)*

## 6. IAM & Keyless Backup Design

1. **Dynamic Group (`dg-oci-lab-a1`):** Matches the single Ampere A1 instance OCID (or compartment + freeform tag).
   ```text
   ALL {instance.compartment.id = '<lab_compartment_ocid>', tag.lab.role.value = 'app-observability'}
   ```
2. **Least-Privilege IAM Policy (`pol-oci-lab-backup`):** Allows only creating/overwriting objects in the single backup bucket (no delete or tenancy-wide access).
   ```text
   Allow dynamic-group dg-oci-lab-a1 to read buckets in compartment <lab_compartment> where target.bucket.name = '<backup_bucket>'
   Allow dynamic-group dg-oci-lab-a1 to manage objects in compartment <lab_compartment> where all {target.bucket.name = '<backup_bucket>', any {request.permission = 'OBJECT_CREATE', request.permission = 'OBJECT_OVERWRITE', request.permission = 'OBJECT_INSPECT'}}
   ```
3. **Private Network Path:** `backup-to-objectstorage.sh` runs `oci os object put --auth instance_principal --no-multipart ...` (or guards archives `< 128 MiB` so `OBJECT_READ` remains excluded) and travels strictly over the **Service Gateway**.
4. **Cost / Quota Guardrail:** An **Object Lifecycle Policy** auto-deletes backup objects older than **30 days** so usage stays safely inside the **20 GB** Always Free allowance.

## 7. Architecture Decision Records (ADRs)

| ID | Decision | Context & Rationale | Trade-off |
| :--- | :--- | :--- | :--- |
| **ADR-001** | **Prometheus + Loki + Grafana instead of Wazuh 5.0** | Wazuh 5.0 requires 4 vCPU / 8 GB RAM minimum, exceeding the Always Free Ampere A1 cap (`2 OCPUs / 12 GB RAM`). The PLG + Alloy stack runs comfortably within the free quota. | Less out-of-the-box EDR/FIM than Wazuh; compensated by custom LogQL alerts and host hardening. |
| **ADR-002** | **Grafana Alloy instead of Promtail** | Promtail is deprecated/end-of-life trajectory; Alloy is Grafana's active unified telemetry collector for `journald`/SSH logs on both Bastion and A1. | Slightly steeper HCL-style config (`alloy-config.alloy`). |
| **ADR-003** | **Docker Engine + Docker Compose on ARM64 A1** | Cloud Shell ships Podman, but the A1 VM starts clean. Standardizing explicitly on Docker Engine + Compose with pinned ARM64 tags avoids Podman/Docker Compose incompatibilities. | Requires installing Docker Engine via Ansible in Phase 3. |
| **ADR-004** | **Instance Principal + Service GW for keyless backups** | Satisfies the zero-hardcoded-API-keys requirement while keeping backup traffic off the public internet. | Requires Dynamic Group + IAM policy bootstrap in `iam.tf`. |
| **ADR-005** | **Private Grafana (SSH tunnel) + TLS Flexible LB + Cloud Shell Private Network** | Prevents exposing Grafana over plain HTTP and removes the need for `0.0.0.0/0` SSH rules while handling Cloud Shell's changing public egress IP. | Requires opening an SSH tunnel to view Grafana dashboards. |
| **ADR-006** | **Object Storage remote `tfstate` & A1-safe Phase 4 checks** | S3-compatible remote state survives Cloud Shell resets and works in Codespaces. Avoiding a blind full `terraform destroy` on the A1 instance protects against OCI `Out of Host Capacity`. | Requires bootstrapping the state bucket once before `terraform init`; Phase 4 uses `-target` destroy on non-A1 resources or zero-drift plan checks. |
