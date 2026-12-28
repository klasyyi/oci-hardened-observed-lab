# IAM Isolation, Dynamic Group & Least-Privilege Policy (Keyless Backups)
#
# Grants the Ampere A1 VM (via OCI Instance Principal) strictly limited write/inspect
# access to the single backup Object Storage bucket — zero API keys on VMs, no delete
# permission, and no access to the remote tfstate bucket or other compartments.
#
# Note: On Identity-Domain tenancies, `oci_identity_dynamic_group` manages a dynamic
# group in the Default domain via the tenancy OCID. If your tenancy uses a custom
# domain, prefix the dynamic group name in the policy (e.g., `<DomainName>/dg-oci-lab-a1`).

resource "oci_identity_compartment" "lab" {
  compartment_id = coalesce(var.parent_compartment_ocid, var.tenancy_ocid)
  name           = var.compartment_name
  description    = "Dedicated compartment for Hardened & Observed OCI Cloud Lab (Always Free, ap-singapore-1)."
  enable_delete  = false

  freeform_tags = local.common_freeform_tags
}

# Defined tag namespace & key required for Dynamic Group tag-based matching rules.
# (OCI IAM Dynamic Group rules only evaluate defined tags via `tag.<ns>.<key>.value`.)
resource "oci_identity_tag_namespace" "lab" {
  compartment_id = oci_identity_compartment.lab.id
  name           = "lab"
  description    = "Tag namespace for OCI Cloud Lab IAM dynamic group scoping."

  freeform_tags = local.common_freeform_tags
}

resource "oci_identity_tag" "role" {
  tag_namespace_id = oci_identity_tag_namespace.lab.id
  name             = "role"
  description      = "Workload role tag used to scope Dynamic Group membership (e.g., app-observability)."

  validator {
    validator_type = "ENUM"
    values         = ["app-observability", "bastion"]
  }

  freeform_tags = local.common_freeform_tags
}

locals {
  # Prefer exact single-instance OCID when provided after Phase 2; otherwise scope
  # strictly to instances inside the lab compartment carrying defined tag lab.role.
  a1_dg_matching_rule = (
    var.a1_instance_ocid != ""
    ? "ALL {instance.id = '${var.a1_instance_ocid}'}"
    : "ALL {instance.compartment.id = '${oci_identity_compartment.lab.id}', tag.${oci_identity_tag_namespace.lab.name}.${oci_identity_tag.role.name}.value = '${var.a1_role_tag_value}'}"
  )
}

resource "oci_identity_dynamic_group" "a1_app" {
  compartment_id = var.tenancy_ocid
  name           = "dg-${var.project_prefix}-a1"
  description    = "Dynamic Group matching the private Ampere A1 observability/app VM for keyless Instance Principal backups."
  matching_rule  = local.a1_dg_matching_rule

  freeform_tags = local.common_freeform_tags
}

resource "oci_identity_policy" "backup_least_privilege" {
  compartment_id = oci_identity_compartment.lab.id
  name           = "pol-${var.project_prefix}-backup"
  description    = "Least-privilege policy allowing dg-${var.project_prefix}-a1 to create/overwrite/inspect objects in ${var.backup_bucket_name} only."

  statements = [
    # Use `read buckets` (BUCKET_INSPECT + BUCKET_READ) rather than `use buckets`
    # so the Instance Principal cannot call BUCKET_UPDATE (UpdateBucket / DeleteObjectLifecyclePolicy).
    "Allow dynamic-group ${oci_identity_dynamic_group.a1_app.name} to read buckets in compartment id ${oci_identity_compartment.lab.id} where target.bucket.name = '${var.backup_bucket_name}'",
    "Allow dynamic-group ${oci_identity_dynamic_group.a1_app.name} to manage objects in compartment id ${oci_identity_compartment.lab.id} where all {target.bucket.name = '${var.backup_bucket_name}', any {request.permission = 'OBJECT_CREATE', request.permission = 'OBJECT_OVERWRITE', request.permission = 'OBJECT_INSPECT'}}",
  ]

  freeform_tags = local.common_freeform_tags

  depends_on = [
    oci_identity_compartment.lab,
    oci_identity_dynamic_group.a1_app,
  ]
}
