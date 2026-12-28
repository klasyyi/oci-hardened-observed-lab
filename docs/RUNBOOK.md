# Operator Runbook — Hardened & Observed OCI Cloud Lab

Step-by-step operational procedures for executing inside **OCI Cloud Shell** (with GitHub Codespaces fallback).

## 1. OCI Cloud Shell Initial Setup
1. Log in to the OCI Console in region **Singapore (`ap-singapore-1`)**.
2. Open **Cloud Shell** from the top console bar (Oracle Linux 8, 5 GB persistent `$HOME`, zero local laptop installs).
3. Verify pre-installed tools:
   ```bash
   git --version
   terraform version
   ansible --version
   oci --version
   ```
4. Clone this repository into `$HOME`:
   ```bash
   git clone <your-repo-url> oci-hardened-observed-lab
   cd oci-hardened-observed-lab
   ```
5. *(Recommended after Phase 1 VCN exists)* In the Cloud Shell toolbar, click **Network → Private network definition setup** and attach Cloud Shell to the lab VCN / private-access subnet so Ansible can reach Bastion TCP `22` without opening `0.0.0.0/0`.

## 2. GitHub Codespaces Fallback (If `Out of Host Capacity` Hits)
If OCI returns `Out of host capacity` when provisioning the Ampere A1 VM:
1. Open the repo in **GitHub Codespaces** (GitHub Free: 60 hrs/month, 2-core, 15 GB-month storage, `$0` spend limit).
2. Continue Phase scripting, linting (`terraform validate`, `ansible-playbook --syntax-check`, `py scripts/validate_infra.py --json`), and documentation.
3. Re-try `terraform apply` for `compute.tf` in Cloud Shell periodically during off-peak hours (do **not** run automated spam loops that risk tenancy throttling).

## 3. Bootstrap Remote `tfstate` Bucket (One-Time)
Before running `terraform init` with `terraform/backend.tf`:
1. Create a versioned Object Storage bucket (e.g., `oci-lab-tfstate`) in your lab compartment inside `ap-singapore-1`.
2. Generate an OCI Customer Secret Key (stored strictly in Cloud Shell env vars — **never committed to Git**):
   ```bash
   export AWS_ACCESS_KEY_ID="<customer_secret_access_key>"
   export AWS_SECRET_ACCESS_KEY="<customer_secret_key>"
   ```
3. Initialize Terraform:
   ```bash
   cd terraform
   export OCI_NS=$(oci os ns get --query data --raw-output)
   terraform init -reconfigure \
     -backend-config="endpoints={s3=\"https://${OCI_NS}.compat.objectstorage.ap-singapore-1.oraclecloud.com\"}"
   terraform plan -no-color | python3 ../scripts/compact_output.py --mode terraform
   ```

## 4. Ansible Execution via Bastion `ProxyJump`
1. Ensure your SSH public key is passed to Terraform via `TF_VAR_ssh_public_key` (never commit private keys).
2. Generate `ansible/inventory.ini` from `terraform output` using `ansible/inventory.ini.tpl` (remember `ansible/inventory.ini` is gitignored).
3. Dry-run and apply hardening (Phase 2):
   ```bash
   cd ../ansible
   ansible-playbook --check --diff playbook-harden.yml
   ansible-playbook playbook-harden.yml
   ```
4. Apply observability stack (Phase 3):
   ```bash
   ansible-playbook playbook-observability.yml
   ```

## 5. Accessing Private Grafana (SSH Tunnel)
Grafana binds strictly to `127.0.0.1:3000` on the private Ampere A1 host:
```bash
ssh -J opc@<bastion_ip> -L 3000:127.0.0.1:3000 opc@<a1_private_ip> -N
```
*(In Cloud Shell, use Web Preview or port-forwarding if viewing from a browser, or run the tunnel from a trusted operator machine with the SSH key.)*

## 6. Phase 3 Fault Simulations (Capture Screenshots to `docs/screenshots/`)
Run these three safe drills to verify end-to-end alerting to Discord/Telegram:

1. **CPU Spike (> 85% for 2 min):**
   ```bash
   # On Ampere A1 host (use --timeout 180s to auto-stop safely)
   stress-ng --cpu 2 --cpu-load 95 --timeout 180s
   # Fallback without stress-ng:
   timeout 180s bash -c 'yes > /dev/null & yes > /dev/null & wait'
   ```
2. **Stopped Container:**
   ```bash
   # On Ampere A1 host
   docker stop demo-app
   # Wait ~2 minutes for Grafana alert to fire, capture webhook screenshot, then restore:
   docker start demo-app
   ```
3. **Repeated Failed SSH Logins (>= 5 in 5 min):**
   ```bash
   # Safe loopback / test attempt against Bastion using a nonexistent user
   for i in 1 2 3 4 5 6; do
     ssh -o BatchMode=yes -o ConnectTimeout=3 -o StrictHostKeyChecking=no invaliduser@<bastion_private_or_target_ip> 2>/dev/null || true
   done
   ```
   Verify Alloy forwards the `sshd` auth failures to Loki and Grafana triggers the webhook alert.

## 7. Manual Backup Test & Verification
```bash
# Run on Ampere A1 host as the backup service user / cron target
/usr/local/bin/backup-to-objectstorage.sh

# Verify archive landed in Object Storage (via Instance Principal or Cloud Shell)
oci os object list --bucket-name <backup_bucket> --auth instance_principal
```

## 8. Phase 4 Reproducibility Verification (A1-Safe!)
> **WARNING:** Never run an untargeted `terraform destroy` while keeping your Always Free Ampere A1 allocation — re-creating it frequently hits `Out of Host Capacity`.

Choose either approach:
- **Option A — Zero-drift verification (recommended):**
  ```bash
  cd terraform && terraform plan -detailed-exitcode   # Expect exit code 0 (no changes)
  cd ../ansible && ansible-playbook --check playbook-harden.yml  # Expect changed=0
  ```
- **Option B — Targeted destroy/re-apply on non-A1 resources only:**
  ```bash
  terraform destroy -target=oci_load_balancer_load_balancer.lab_lb
  terraform apply
  ```

## 9. `Out of Host Capacity` Quick Notes
- Confirm region is `ap-singapore-1` and shape is `VM.Standard.A1.Flex` (`ocpus <= 2`, `memory_in_gbs <= 12`).
- Try alternating boot volume/fault domain (leave `fault_domain` unspecified so OCI picks any available FD).
- Avoid destroying an already-running A1 instance.
