# Grounded IaC & Hardening Examples

Use these BAD vs GOOD examples to avoid recurring Always Free, security, firewall, and capacity mistakes.

## Example 1 — Always Free Quotas & Region Lock (`ap-singapore-1`)
- **BAD (exceeds quota / wrong region):**
  ```hcl
  provider "oci" {
    region = "us-ashburn-1"
  }
  resource "oci_core_instance" "app" {
    shape = "VM.Standard.A1.Flex"
    shape_config {
      ocpus         = 4
      memory_in_gbs = 24
    }
  }
  ```
- **GOOD (stays strictly inside Always Free in `ap-singapore-1`):**
  ```hcl
  provider "oci" {
    region = "ap-singapore-1"
  }
  resource "oci_core_instance" "app" {
    shape = "VM.Standard.A1.Flex"
    shape_config {
      ocpus         = 2
      memory_in_gbs = 12
    }
  }
  ```

## Example 2 — Keyless Backups via Instance Principal
- **BAD (hardcoded API key on VM):**
  ```bash
  oci os object put --config-file /home/opc/.oci/config --bucket-name backups --file archive.tar.gz
  ```
- **GOOD (keyless Dynamic Group + Instance Principal over Service GW):**
  ```bash
  set -euo pipefail
  oci os object put \
    --auth instance_principal \
    --bucket-name "$BACKUP_BUCKET" \
    --name "configs/$(date -u +%Y%m%dT%H%M%SZ).tar.gz" \
    --file "$ARCHIVE_PATH"
  ```

## Example 3 — Non-Destructive OCI Host Firewall
- **BAD (flushes OCI default iptables / iSCSI boot rules — can brick VM):**
  ```yaml
  - name: Reset firewall
    ansible.builtin.command: iptables -F
  ```
- **GOOD (additive `firewalld` rules keeping default OCI chains intact):**
  ```yaml
  - name: Allow SSH in firewalld
    ansible.posix.firewalld:
      service: ssh
      permanent: true
      state: enabled
      immediate: true
  ```

## Example 4 — ARM64 Observability: Alloy & Private Grafana
- **BAD (deprecated Promtail, `:latest` tag, public plain-HTTP Grafana):**
  ```yaml
  promtail:
    image: grafana/promtail:latest
  grafana:
    image: grafana/grafana:latest
    ports:
      - "3000:3000"
  ```
- **GOOD (Grafana Alloy, pinned ARM64 tags, localhost-only Grafana):**
  ```yaml
  alloy:
    image: grafana/alloy:v1.5.1
  grafana:
    image: grafana/grafana:11.4.0
    ports:
      - "127.0.0.1:3000:3000"
  ```

## Example 5 — A1-Safe Phase 4 Reproducibility Check
- **BAD (destroys Ampere A1 VM and risks `Out of Host Capacity`):**
  ```bash
  terraform destroy
  terraform apply
  ```
- **GOOD (targeted destroy on non-A1 resource, or zero-drift plan + Ansible check):**
  ```bash
  terraform plan -detailed-exitcode
  ansible-playbook --check playbook-harden.yml
  # Or destroy/re-apply non-A1 resources only:
  terraform destroy -target=oci_load_balancer_load_balancer.lab_lb
  terraform apply
  ```
