# Phase 1 Outputs — Foundation, IAM, Storage & Network Identifiers
# Compute/LB outputs will be added in Phase 2 (compute.tf, loadbalancer.tf).

output "region" {
  description = "Locked OCI deployment region."
  value       = var.region
}

output "compartment_id" {
  description = "OCID of the dedicated lab compartment."
  value       = oci_identity_compartment.lab.id
}

output "compartment_name" {
  description = "Name of the dedicated lab compartment."
  value       = oci_identity_compartment.lab.name
}

output "dynamic_group_id" {
  description = "OCID of the Ampere A1 Instance Principal Dynamic Group."
  value       = oci_identity_dynamic_group.a1_app.id
}

output "dynamic_group_name" {
  description = "Name of the Ampere A1 Instance Principal Dynamic Group."
  value       = oci_identity_dynamic_group.a1_app.name
}

output "backup_policy_id" {
  description = "OCID of the least-privilege backup IAM policy."
  value       = oci_identity_policy.backup_least_privilege.id
}

output "tag_namespace_name" {
  description = "Defined tag namespace used by the Dynamic Group rule."
  value       = oci_identity_tag_namespace.lab.name
}

output "role_tag_name" {
  description = "Defined tag key used by the Dynamic Group rule."
  value       = oci_identity_tag.role.name
}

output "object_storage_namespace" {
  description = "OCI Object Storage namespace for this tenancy."
  value       = data.oci_objectstorage_namespace.this.namespace
}

output "tfstate_bucket_name" {
  description = "Versioned Object Storage bucket name for Terraform remote state."
  value       = oci_objectstorage_bucket.tfstate.name
}

output "backup_bucket_name" {
  description = "Lifecycle-managed (30-day) Object Storage bucket name for backups."
  value       = oci_objectstorage_bucket.backups.name
}

output "s3_backend_endpoint" {
  description = "S3-compatible Object Storage endpoint URL for terraform init -backend-config."
  value       = "https://${data.oci_objectstorage_namespace.this.namespace}.compat.objectstorage.${var.region}.oraclecloud.com"
}

output "vcn_id" {
  description = "OCID of the lab VCN (10.0.0.0/16)."
  value       = oci_core_vcn.lab.id
}

output "internet_gateway_id" {
  description = "OCID of the Internet Gateway."
  value       = oci_core_internet_gateway.igw.id
}

output "nat_gateway_id" {
  description = "OCID of the NAT Gateway."
  value       = oci_core_nat_gateway.nat.id
}

output "service_gateway_id" {
  description = "OCID of the Service Gateway."
  value       = oci_core_service_gateway.sgw.id
}

output "public_subnet_id" {
  description = "OCID of the public subnet (Flexible LB + Bastion)."
  value       = oci_core_subnet.public.id
}

output "private_subnet_id" {
  description = "OCID of the private subnet (Ampere A1 host, no public IP)."
  value       = oci_core_subnet.private.id
}

output "nsg_lb_id" {
  description = "OCID of nsg-lb."
  value       = oci_core_network_security_group.lb.id
}

output "nsg_bastion_id" {
  description = "OCID of nsg-bastion."
  value       = oci_core_network_security_group.bastion.id
}

output "nsg_app_id" {
  description = "OCID of nsg-app."
  value       = oci_core_network_security_group.app.id
}
