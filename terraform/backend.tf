# OCI Object Storage S3-Compatible Remote State Backend (Terraform 1.6+)
#
# One-time Cloud Shell bootstrap (per docs/RUNBOOK.md):
#   1. Create the versioned bucket `oci-lab-tfstate` in ap-singapore-1.
#   2. Export your OCI Customer Secret Key strictly via env vars (never commit secrets):
#        export AWS_ACCESS_KEY_ID="<customer_secret_access_key>"
#        export AWS_SECRET_ACCESS_KEY="<customer_secret_key>"
#        export OCI_NS=$(oci os ns get --query data --raw-output)
#   3. Initialize by supplying the S3-compatible endpoint via -backend-config:
#        terraform init -reconfigure \
#          -backend-config="endpoints={s3=\"https://${OCI_NS}.compat.objectstorage.ap-singapore-1.oraclecloud.com\"}"

terraform {
  backend "s3" {
    bucket = "oci-lab-tfstate"
    key    = "oci-hardened-observed-lab/terraform.tfstate"
    region = "ap-singapore-1"

    skip_region_validation      = true
    skip_credentials_validation = true
    skip_metadata_api_check     = true
    skip_requesting_account_id  = true
    skip_s3_checksum            = true
    use_path_style              = true
  }
}
