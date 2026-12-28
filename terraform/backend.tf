# OCI Object Storage S3-Compatible Remote State Backend
#
# One-time Cloud Shell bootstrap (per docs/RUNBOOK.md):
#   1. Create the versioned bucket `oci-lab-tfstate` in ap-singapore-1 (or apply storage.tf
#      with a temporary local backend first, then run `terraform init -migrate-state`).
#   2. Export your OCI Customer Secret Key strictly via env vars (never commit secrets):
#        export AWS_ACCESS_KEY_ID="<customer_secret_access_key>"
#        export AWS_SECRET_ACCESS_KEY="<customer_secret_key>"
#   3. Initialize by replacing <TENANCY_NAMESPACE> or passing:
#        terraform init -backend-config="endpoint=https://<TENANCY_NAMESPACE>.compat.objectstorage.ap-singapore-1.oraclecloud.com"
#
# Note: Terraform 1.6+ emits a deprecation warning for `endpoint` / `force_path_style`
# in favor of `endpoints = { s3 = "..." }` / `use_path_style = true`. These flags remain
# here for compatibility with Terraform 1.5+ and workspace conventions (SKILL.md).

terraform {
  backend "s3" {
    bucket   = "oci-lab-tfstate"
    key      = "oci-hardened-observed-lab/terraform.tfstate"
    region   = "ap-singapore-1"
    endpoint = "https://<TENANCY_NAMESPACE>.compat.objectstorage.ap-singapore-1.oraclecloud.com"

    skip_region_validation      = true
    skip_credentials_validation = true
    skip_metadata_api_check     = true
    force_path_style            = true
  }
}
