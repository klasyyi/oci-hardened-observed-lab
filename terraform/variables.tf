# Input Variables — Phase 1 Foundation (and forward-compatible Phase 2 inputs)
# Pass sensitive/environment-specific values via TF_VAR_* environment variables
# in OCI Cloud Shell. Never commit terraform.tfvars or private keys to Git.

variable "region" {
  description = "OCI region identifier — strictly locked to Singapore (ap-singapore-1)."
  type        = string
  default     = "ap-singapore-1"

  validation {
    condition     = var.region == "ap-singapore-1"
    error_message = "Region must remain strictly locked to 'ap-singapore-1' per project fence rules."
  }
}

variable "tenancy_ocid" {
  description = "OCI tenancy OCID (supply via TF_VAR_tenancy_ocid)."
  type        = string

  validation {
    condition     = startswith(var.tenancy_ocid, "ocid1.tenancy.")
    error_message = "tenancy_ocid must be a valid OCI tenancy OCID starting with 'ocid1.tenancy.'."
  }
}

variable "parent_compartment_ocid" {
  description = "Optional parent compartment OCID for the lab compartment. Defaults to tenancy_ocid when empty."
  type        = string
  default     = ""

  validation {
    condition     = var.parent_compartment_ocid == "" || startswith(var.parent_compartment_ocid, "ocid1.tenancy.") || startswith(var.parent_compartment_ocid, "ocid1.compartment.")
    error_message = "parent_compartment_ocid must be empty or a valid tenancy/compartment OCID."
  }
}

variable "compartment_name" {
  description = "Name of the dedicated OCI lab compartment."
  type        = string
  default     = "oci-lab-compartment"
}

variable "project_prefix" {
  description = "Resource naming prefix for the lab."
  type        = string
  default     = "oci-lab"
}

# ---------------------------------------------------------------------------
# Networking (VCN, Subnets, Restricted SSH)
# ---------------------------------------------------------------------------

variable "vcn_cidr" {
  description = "CIDR block for the dedicated lab VCN."
  type        = string
  default     = "10.0.0.0/16"

  validation {
    condition     = can(cidrnetmask(var.vcn_cidr))
    error_message = "vcn_cidr must be a valid IPv4 CIDR block."
  }
}

variable "public_subnet_cidr" {
  description = "CIDR block for the public subnet hosting Flexible LB and Bastion."
  type        = string
  default     = "10.0.1.0/24"

  validation {
    condition     = can(cidrnetmask(var.public_subnet_cidr))
    error_message = "public_subnet_cidr must be a valid IPv4 CIDR block."
  }
}

variable "private_subnet_cidr" {
  description = "CIDR block for the private subnet hosting the Ampere A1 VM (no public IP)."
  type        = string
  default     = "10.0.2.0/24"

  validation {
    condition     = can(cidrnetmask(var.private_subnet_cidr))
    error_message = "private_subnet_cidr must be a valid IPv4 CIDR block."
  }
}

variable "ssh_allowed_cidrs" {
  description = "List of trusted CIDRs (Cloud Shell Private Network subnet/IP or operator /32) permitted to reach Bastion TCP 22. Defaults to empty; 0.0.0.0/0 and ::/0 are forbidden."
  type        = list(string)
  default     = []

  validation {
    condition = alltrue([
      for cidr in var.ssh_allowed_cidrs :
      can(cidrhost(cidr, 0)) && cidr != "0.0.0.0/0" && cidr != "::/0"
    ])
    error_message = "ssh_allowed_cidrs entries must be valid CIDRs and must NEVER contain 0.0.0.0/0 or ::/0."
  }
}

variable "demo_app_port" {
  description = "Internal TCP port where the Demo App listens on the Ampere A1 host."
  type        = number
  default     = 8080

  validation {
    condition     = var.demo_app_port >= 1024 && var.demo_app_port <= 65535
    error_message = "demo_app_port must be an unprivileged TCP port between 1024 and 65535."
  }
}

# ---------------------------------------------------------------------------
# IAM & Dynamic Group Scoping
# ---------------------------------------------------------------------------

variable "a1_role_tag_value" {
  description = "Defined tag value for lab.role used by the Ampere A1 Dynamic Group matching rule."
  type        = string
  default     = "app-observability"

  validation {
    condition     = var.a1_role_tag_value == "app-observability"
    error_message = "a1_role_tag_value must be 'app-observability' so the Dynamic Group never matches the Bastion VM."
  }
}

variable "a1_instance_ocid" {
  description = "Optional exact Ampere A1 instance OCID to tighten Dynamic Group membership after Phase 2 compute creation."
  type        = string
  default     = ""

  validation {
    condition     = var.a1_instance_ocid == "" || startswith(var.a1_instance_ocid, "ocid1.instance.")
    error_message = "a1_instance_ocid must be empty or a valid OCI instance OCID."
  }
}

# ---------------------------------------------------------------------------
# Object Storage & Always Free 30-Day Lifecycle Guardrail
# ---------------------------------------------------------------------------

variable "tfstate_bucket_name" {
  description = "Name of the versioned Object Storage bucket holding Terraform remote state."
  type        = string
  default     = "oci-lab-tfstate"
}

variable "backup_bucket_name" {
  description = "Name of the Object Storage bucket storing keyless Instance Principal backups."
  type        = string
  default     = "oci-lab-backups"
}

variable "backup_retention_days" {
  description = "Auto-delete lifecycle window in days for the backup bucket (max 30 days to stay inside Always Free 20 GB)."
  type        = number
  default     = 30

  validation {
    condition     = var.backup_retention_days >= 1 && var.backup_retention_days <= 30
    error_message = "backup_retention_days must be between 1 and 30 days to protect the 20 GB Always Free Object Storage budget."
  }
}

# ---------------------------------------------------------------------------
# Forward-Compatible Phase 2 Inputs (Compute SSH Public Key)
# ---------------------------------------------------------------------------

variable "ssh_public_key" {
  description = "SSH public key material for Bastion and Ampere A1 VMs (Phase 2). Supply via TF_VAR_ssh_public_key; never supply a private key."
  type        = string
  default     = ""
}
