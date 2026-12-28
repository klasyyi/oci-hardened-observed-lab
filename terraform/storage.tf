# Object Storage — Remote Terraform State & 30-Day Lifecycle Backup Bucket
#
# Both buckets stay strictly private (`NoPublicAccess`) inside the Always Free
# 20 GB combined Object Storage allowance.
#
# Bootstrap note for `tfstate` bucket:
#   If you pre-created `oci-lab-tfstate` in Cloud Shell for backend.tf, import it
#   into state rather than recreating it:
#     terraform import oci_objectstorage_bucket.tfstate n/<namespace>/b/oci-lab-tfstate

data "oci_objectstorage_namespace" "this" {
  compartment_id = var.tenancy_ocid
}

# ---------------------------------------------------------------------------
# Versioned Remote State Bucket (with lifecycle protection)
# ---------------------------------------------------------------------------

resource "oci_objectstorage_bucket" "tfstate" {
  compartment_id = oci_identity_compartment.lab.id
  namespace      = data.oci_objectstorage_namespace.this.namespace
  name           = var.tfstate_bucket_name
  access_type    = "NoPublicAccess"
  storage_tier   = "Standard"
  versioning     = "Enabled"

  freeform_tags = merge(local.common_freeform_tags, {
    "purpose" = "terraform-remote-state"
  })

  lifecycle {
    prevent_destroy = true
  }
}

resource "oci_objectstorage_object_lifecycle_policy" "tfstate_retention" {
  bucket    = oci_objectstorage_bucket.tfstate.name
  namespace = oci_objectstorage_bucket.tfstate.namespace

  # Expire superseded state versions only — active terraform.tfstate is never deleted.
  rules {
    name        = "delete-previous-tfstate-versions-30d"
    action      = "DELETE"
    target      = "previous-object-versions"
    is_enabled  = true
    time_amount = tostring(var.backup_retention_days)
    time_unit   = "DAYS"
  }

  rules {
    name        = "abort-incomplete-tfstate-multipart-uploads"
    action      = "ABORT"
    target      = "multipart-uploads"
    is_enabled  = true
    time_amount = "1"
    time_unit   = "DAYS"
  }
}

# ---------------------------------------------------------------------------
# Backup Bucket (30-Day Auto-Delete Lifecycle Policy)
# ---------------------------------------------------------------------------

resource "oci_objectstorage_bucket" "backups" {
  compartment_id        = oci_identity_compartment.lab.id
  namespace             = data.oci_objectstorage_namespace.this.namespace
  name                  = var.backup_bucket_name
  access_type           = "NoPublicAccess"
  storage_tier          = "Standard"
  versioning            = "Disabled"
  object_events_enabled = false

  freeform_tags = merge(local.common_freeform_tags, {
    "purpose" = "automated-backups"
  })
}

resource "oci_objectstorage_object_lifecycle_policy" "backups_30d" {
  bucket    = oci_objectstorage_bucket.backups.name
  namespace = oci_objectstorage_bucket.backups.namespace

  rules {
    name        = "delete-backups-after-30-days"
    action      = "DELETE"
    target      = "objects"
    is_enabled  = true
    time_amount = tostring(var.backup_retention_days)
    time_unit   = "DAYS"
  }

  rules {
    name        = "abort-incomplete-backup-multipart-uploads"
    action      = "ABORT"
    target      = "multipart-uploads"
    is_enabled  = true
    time_amount = "1"
    time_unit   = "DAYS"
  }
}
