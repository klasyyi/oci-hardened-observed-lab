# Phase 1 Review — PASS

- **Date:** 2026-12-28
- **Scope:** Phase 1 — Terraform Foundation, IAM (Dynamic Group + Instance Principal), Object Storage (remote state + 30d lifecycle), and VCN/NSGs.
- **Revisions used:** 1 / 2 (Attempt 2 passed both gates)
- **Gate 1 (`validate_infra.py --phase 1 --json`):** PASS (checked 22 files, 0 errors, 0 warnings)
- **Gate 2 (Fresh Reviewer):** PASS — 0 critical, 0 major, 3 minor findings (recorded from Fresh Reviewer P1 #2, conversation `55ac7df2-90c4-4e20-9ef6-5018c0d52c6b`; orchestrator hit the old 1.2M `with_budget` token cap immediately after the reviewer finished, so this report was persisted directly and default `max_tokens` was raised to `4000000`).

## Builder Summary
- **Attempt 1 (`Builder P1 #1`):** Scaffolded all 7 Phase 1 Terraform files locked to `ap-kulai-2`, private Object Storage buckets with 30-day lifecycle rules, VCN (`10.0.0.0/16`) + public/private subnets + IGW/NAT/SGW + role-scoped NSGs, and Dynamic Group/policy IAM.
- **Fresh Reviewer P1 #1:** Flagged over-broad `to use buckets` permission in `terraform/iam.tf` (grants `BUCKET_UPDATE`, allowing `UpdateBucket` / `DeleteObjectLifecyclePolicy`).
- **Attempt 2 (`Builder P1 #2`):** Tightened `terraform/iam.tf` from `to use buckets` to `to read buckets` and ensured OCI Dynamic Group defined-tag syntax (`tag.lab.role.value`).
- **Fresh Reviewer P1 #2:** Passed with 0 critical, 0 major, and 3 minor findings.

## Phase 1 Files Generated
- `terraform/provider.tf`
- `terraform/backend.tf`
- `terraform/iam.tf`
- `terraform/storage.tf`
- `terraform/variables.tf`
- `terraform/network.tf`
- `terraform/outputs.tf`

## Minor Findings & Follow-Up Status
- **`docs/ARCHITECTURE.md` (resolved):** Updated Section 6 example from `to use buckets` to `to read buckets` and `tag.lab.role` to `tag.lab.role.value` to match `terraform/iam.tf`.
- **`terraform/variables.tf` (resolved):** Added a `validation` block locking `var.a1_role_tag_value` to `"app-observability"` so it cannot be overridden to `"bastion"`.
- **`terraform/iam.tf` (Phase 3 follow-up):** Least-privilege `manage objects` intentionally excludes `OBJECT_READ`. Ensure Phase 3's `scripts/backup-to-objectstorage.sh` passes `--no-multipart` (or guards archive size `< 128 MiB`) so `CommitMultipartUpload` is never invoked.

## Manual Cloud Shell Follow-Up (Gate 3)
1. Confirm remote state bucket (`oci-lab-tfstate`) exists and export S3 Customer Secret Key env vars (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`) inside OCI Cloud Shell.
2. Supply `TF_VAR_tenancy_ocid` (and `TF_VAR_operator_ssh_cidr` / `TF_VAR_ssh_public_key` when ready).
3. Run `cd terraform && terraform init && terraform plan` in OCI Cloud Shell (0 local laptop installs).

## Addendum — Home Region Switch (2026-12-28)
- Migrated region lock from `ap-kulai-2` (`JBP`) to `ap-singapore-1` (`SIN`) after confirming the tenancy's Always Free Home Region in the OCI Console (avoiding paid Pay-As-You-Go multi-region subscription).
- Updated Terraform files (`variables.tf`, `backend.tf`, `provider.tf`, `iam.tf`, `network.tf`), validator/orchestrator (`validate_infra.py`, `build_and_review.py`), rules/skills, and docs (`ARCHITECTURE.md`, `RUNBOOK.md`, `README.md`).
- User action required to finish syncing the read-only fence: update lines 14 and 66 of `docs/PROJECT_SPEC.md` and run `py scripts/validate_infra.py --update-hash`.

