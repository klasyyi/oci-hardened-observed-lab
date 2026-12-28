# Terraform & OCI Provider Configuration — Hardened & Observed OCI Cloud Lab
# Region is locked to Malaysia West 2 – Kulai (ap-kulai-2), the tenancy home region.
# Authentication relies on OCI Cloud Shell delegation token, Instance Principal,
# or environment/CLI configuration (zero hardcoded API keys or private key paths).

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    oci = {
      source  = "oracle/oci"
      version = "~> 10.1"
    }
  }
}

provider "oci" {
  region = var.region
}

locals {
  common_freeform_tags = {
    "project"    = var.project_prefix
    "managed_by" = "terraform"
    "tier"       = "always-free"
    "region"     = var.region
  }
}
