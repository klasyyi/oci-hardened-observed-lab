# Networking — VCN, Subnets, Gateways, Route Tables & Role-Scoped NSGs
#
# Region: ap-singapore-1 (region key: SIN)
# Security posture:
#   - Dedicated empty Security Lists override OCI's permissive default Security List
#     (which opens TCP 22 to 0.0.0.0/0), so all traffic is governed strictly by NSGs.
#   - Private subnet prohibits public IPs and internet ingress.
#   - Bastion SSH (TCP 22) accepts only var.ssh_allowed_cidrs (never 0.0.0.0/0).
#   - Grafana (TCP 3000) is NEVER exposed in any NSG (localhost SSH tunnel only).

data "oci_core_services" "all_services" {
  filter {
    name   = "name"
    values = ["^All .* Services In Oracle Services Network$"]
    regex  = true
  }
}

# ---------------------------------------------------------------------------
# VCN & Gateways
# ---------------------------------------------------------------------------

resource "oci_core_vcn" "lab" {
  compartment_id = oci_identity_compartment.lab.id
  cidr_blocks    = [var.vcn_cidr]
  display_name   = "${var.project_prefix}-vcn"
  dns_label      = "ocilabvcn"

  freeform_tags = local.common_freeform_tags
}

resource "oci_core_internet_gateway" "igw" {
  compartment_id = oci_identity_compartment.lab.id
  vcn_id         = oci_core_vcn.lab.id
  display_name   = "${var.project_prefix}-igw"
  enabled        = true

  freeform_tags = local.common_freeform_tags
}

resource "oci_core_nat_gateway" "nat" {
  compartment_id = oci_identity_compartment.lab.id
  vcn_id         = oci_core_vcn.lab.id
  display_name   = "${var.project_prefix}-nat-gw"
  block_traffic  = false

  freeform_tags = local.common_freeform_tags
}

resource "oci_core_service_gateway" "sgw" {
  compartment_id = oci_identity_compartment.lab.id
  vcn_id         = oci_core_vcn.lab.id
  display_name   = "${var.project_prefix}-service-gw"

  services {
    service_id = data.oci_core_services.all_services.services[0].id
  }

  freeform_tags = local.common_freeform_tags
}

# ---------------------------------------------------------------------------
# Route Tables
# ---------------------------------------------------------------------------

resource "oci_core_route_table" "public" {
  compartment_id = oci_identity_compartment.lab.id
  vcn_id         = oci_core_vcn.lab.id
  display_name   = "rt-public"

  route_rules {
    description       = "Default internet egress/ingress via Internet Gateway"
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.igw.id
  }

  freeform_tags = local.common_freeform_tags
}

resource "oci_core_route_table" "private" {
  compartment_id = oci_identity_compartment.lab.id
  vcn_id         = oci_core_vcn.lab.id
  display_name   = "rt-private"

  route_rules {
    description       = "Outbound internet via NAT Gateway (image pulls, OS updates, webhooks)"
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_nat_gateway.nat.id
  }

  route_rules {
    description       = "Private OCI Services (Object Storage backups) via Service Gateway"
    destination       = data.oci_core_services.all_services.services[0].cidr_block
    destination_type  = "SERVICE_CIDR_BLOCK"
    network_entity_id = oci_core_service_gateway.sgw.id
  }

  freeform_tags = local.common_freeform_tags
}

# ---------------------------------------------------------------------------
# Empty Security Lists (disable permissive default subnet-wide rules)
# ---------------------------------------------------------------------------

resource "oci_core_security_list" "public_empty" {
  compartment_id = oci_identity_compartment.lab.id
  vcn_id         = oci_core_vcn.lab.id
  display_name   = "sl-public-empty"

  freeform_tags = local.common_freeform_tags
}

resource "oci_core_security_list" "private_empty" {
  compartment_id = oci_identity_compartment.lab.id
  vcn_id         = oci_core_vcn.lab.id
  display_name   = "sl-private-empty"

  freeform_tags = local.common_freeform_tags
}

# ---------------------------------------------------------------------------
# Subnets
# ---------------------------------------------------------------------------

resource "oci_core_subnet" "public" {
  compartment_id             = oci_identity_compartment.lab.id
  vcn_id                     = oci_core_vcn.lab.id
  cidr_block                 = var.public_subnet_cidr
  display_name               = "${var.project_prefix}-subnet-public"
  dns_label                  = "pubsub"
  prohibit_public_ip_on_vnic = false
  prohibit_internet_ingress  = false
  route_table_id             = oci_core_route_table.public.id
  security_list_ids          = [oci_core_security_list.public_empty.id]

  freeform_tags = local.common_freeform_tags
}

resource "oci_core_subnet" "private" {
  compartment_id             = oci_identity_compartment.lab.id
  vcn_id                     = oci_core_vcn.lab.id
  cidr_block                 = var.private_subnet_cidr
  display_name               = "${var.project_prefix}-subnet-private"
  dns_label                  = "privsub"
  prohibit_public_ip_on_vnic = true
  prohibit_internet_ingress  = true
  route_table_id             = oci_core_route_table.private.id
  security_list_ids          = [oci_core_security_list.private_empty.id]

  freeform_tags = local.common_freeform_tags
}

# ---------------------------------------------------------------------------
# Network Security Groups (NSGs)
# ---------------------------------------------------------------------------

resource "oci_core_network_security_group" "lb" {
  compartment_id = oci_identity_compartment.lab.id
  vcn_id         = oci_core_vcn.lab.id
  display_name   = "nsg-lb"

  freeform_tags = local.common_freeform_tags
}

resource "oci_core_network_security_group" "bastion" {
  compartment_id = oci_identity_compartment.lab.id
  vcn_id         = oci_core_vcn.lab.id
  display_name   = "nsg-bastion"

  freeform_tags = local.common_freeform_tags
}

resource "oci_core_network_security_group" "app" {
  compartment_id = oci_identity_compartment.lab.id
  vcn_id         = oci_core_vcn.lab.id
  display_name   = "nsg-app"

  freeform_tags = local.common_freeform_tags
}

# --- nsg-lb rules ---

resource "oci_core_network_security_group_security_rule" "lb_ingress_https" {
  network_security_group_id = oci_core_network_security_group.lb.id
  direction                 = "INGRESS"
  protocol                  = "6" # TCP
  source                    = "0.0.0.0/0"
  source_type               = "CIDR_BLOCK"
  stateless                 = false
  description               = "Public HTTPS traffic to Flexible LB (TLS termination)"

  tcp_options {
    destination_port_range {
      min = 443
      max = 443
    }
  }
}

resource "oci_core_network_security_group_security_rule" "lb_ingress_http_redirect" {
  network_security_group_id = oci_core_network_security_group.lb.id
  direction                 = "INGRESS"
  protocol                  = "6" # TCP
  source                    = "0.0.0.0/0"
  source_type               = "CIDR_BLOCK"
  stateless                 = false
  description               = "Public HTTP traffic for redirect to HTTPS on Flexible LB"

  tcp_options {
    destination_port_range {
      min = 80
      max = 80
    }
  }
}

resource "oci_core_network_security_group_security_rule" "lb_ingress_icmp_pmtu" {
  network_security_group_id = oci_core_network_security_group.lb.id
  direction                 = "INGRESS"
  protocol                  = "1" # ICMP
  source                    = "0.0.0.0/0"
  source_type               = "CIDR_BLOCK"
  stateless                 = false
  description               = "ICMP Fragmentation Needed (Path MTU discovery)"

  icmp_options {
    type = 3
    code = 4
  }
}

resource "oci_core_network_security_group_security_rule" "lb_egress_demo_app" {
  network_security_group_id = oci_core_network_security_group.lb.id
  direction                 = "EGRESS"
  protocol                  = "6" # TCP
  destination               = oci_core_network_security_group.app.id
  destination_type          = "NETWORK_SECURITY_GROUP"
  stateless                 = false
  description               = "Forward traffic from Flexible LB to Demo App on private A1 host"

  tcp_options {
    destination_port_range {
      min = var.demo_app_port
      max = var.demo_app_port
    }
  }
}

# --- nsg-bastion rules ---

resource "oci_core_network_security_group_security_rule" "bastion_ingress_ssh" {
  for_each = toset(var.ssh_allowed_cidrs)

  network_security_group_id = oci_core_network_security_group.bastion.id
  direction                 = "INGRESS"
  protocol                  = "6" # TCP
  source                    = each.value
  source_type               = "CIDR_BLOCK"
  stateless                 = false
  description               = "Restricted SSH key-only access from Cloud Shell Private Network / operator CIDR"

  tcp_options {
    destination_port_range {
      min = 22
      max = 22
    }
  }
}

resource "oci_core_network_security_group_security_rule" "bastion_ingress_node_exporter" {
  network_security_group_id = oci_core_network_security_group.bastion.id
  direction                 = "INGRESS"
  protocol                  = "6" # TCP
  source                    = oci_core_network_security_group.app.id
  source_type               = "NETWORK_SECURITY_GROUP"
  stateless                 = false
  description               = "Prometheus scrape of Bastion node_exporter from private A1 host"

  tcp_options {
    destination_port_range {
      min = 9100
      max = 9100
    }
  }
}

resource "oci_core_network_security_group_security_rule" "bastion_egress_ssh_app" {
  network_security_group_id = oci_core_network_security_group.bastion.id
  direction                 = "EGRESS"
  protocol                  = "6" # TCP
  destination               = oci_core_network_security_group.app.id
  destination_type          = "NETWORK_SECURITY_GROUP"
  stateless                 = false
  description               = "Ansible ProxyJump and SSH tunnel to private A1 host"

  tcp_options {
    destination_port_range {
      min = 22
      max = 22
    }
  }
}

resource "oci_core_network_security_group_security_rule" "bastion_egress_loki" {
  network_security_group_id = oci_core_network_security_group.bastion.id
  direction                 = "EGRESS"
  protocol                  = "6" # TCP
  destination               = oci_core_network_security_group.app.id
  destination_type          = "NETWORK_SECURITY_GROUP"
  stateless                 = false
  description               = "Grafana Alloy log push from Bastion to Loki on private A1 host"

  tcp_options {
    destination_port_range {
      min = 3100
      max = 3100
    }
  }
}

resource "oci_core_network_security_group_security_rule" "bastion_egress_https" {
  network_security_group_id = oci_core_network_security_group.bastion.id
  direction                 = "EGRESS"
  protocol                  = "6" # TCP
  destination               = "0.0.0.0/0"
  destination_type          = "CIDR_BLOCK"
  stateless                 = false
  description               = "OS security package updates over HTTPS"

  tcp_options {
    destination_port_range {
      min = 443
      max = 443
    }
  }
}

# Essential link-local egress for Bastion when subnet Security List is empty
resource "oci_core_network_security_group_security_rule" "bastion_egress_dns_udp" {
  network_security_group_id = oci_core_network_security_group.bastion.id
  direction                 = "EGRESS"
  protocol                  = "17" # UDP
  destination               = "169.254.169.254/32"
  destination_type          = "CIDR_BLOCK"
  stateless                 = false
  description               = "OCI VCN DNS resolver (UDP 53)"

  udp_options {
    destination_port_range {
      min = 53
      max = 53
    }
  }
}

resource "oci_core_network_security_group_security_rule" "bastion_egress_dns_tcp" {
  network_security_group_id = oci_core_network_security_group.bastion.id
  direction                 = "EGRESS"
  protocol                  = "6" # TCP
  destination               = "169.254.169.254/32"
  destination_type          = "CIDR_BLOCK"
  stateless                 = false
  description               = "OCI VCN DNS resolver (TCP 53)"

  tcp_options {
    destination_port_range {
      min = 53
      max = 53
    }
  }
}

resource "oci_core_network_security_group_security_rule" "bastion_egress_ntp" {
  network_security_group_id = oci_core_network_security_group.bastion.id
  direction                 = "EGRESS"
  protocol                  = "17" # UDP
  destination               = "169.254.169.254/32"
  destination_type          = "CIDR_BLOCK"
  stateless                 = false
  description               = "OCI link-local NTP clock sync (UDP 123)"

  udp_options {
    destination_port_range {
      min = 123
      max = 123
    }
  }
}

resource "oci_core_network_security_group_security_rule" "bastion_egress_imds" {
  network_security_group_id = oci_core_network_security_group.bastion.id
  direction                 = "EGRESS"
  protocol                  = "6" # TCP
  destination               = "169.254.169.254/32"
  destination_type          = "CIDR_BLOCK"
  stateless                 = false
  description               = "OCI Instance Metadata Service (HTTP 80)"

  tcp_options {
    destination_port_range {
      min = 80
      max = 80
    }
  }
}

# --- nsg-app rules ---

resource "oci_core_network_security_group_security_rule" "app_ingress_demo_app" {
  network_security_group_id = oci_core_network_security_group.app.id
  direction                 = "INGRESS"
  protocol                  = "6" # TCP
  source                    = oci_core_network_security_group.lb.id
  source_type               = "NETWORK_SECURITY_GROUP"
  stateless                 = false
  description               = "Demo App HTTP traffic strictly from Flexible LB"

  tcp_options {
    destination_port_range {
      min = var.demo_app_port
      max = var.demo_app_port
    }
  }
}

resource "oci_core_network_security_group_security_rule" "app_ingress_ssh_bastion" {
  network_security_group_id = oci_core_network_security_group.app.id
  direction                 = "INGRESS"
  protocol                  = "6" # TCP
  source                    = oci_core_network_security_group.bastion.id
  source_type               = "NETWORK_SECURITY_GROUP"
  stateless                 = false
  description               = "Ansible and admin SSH tunnel strictly from Bastion"

  tcp_options {
    destination_port_range {
      min = 22
      max = 22
    }
  }
}

resource "oci_core_network_security_group_security_rule" "app_ingress_loki_bastion" {
  network_security_group_id = oci_core_network_security_group.app.id
  direction                 = "INGRESS"
  protocol                  = "6" # TCP
  source                    = oci_core_network_security_group.bastion.id
  source_type               = "NETWORK_SECURITY_GROUP"
  stateless                 = false
  description               = "Loki log ingestion strictly from Bastion Grafana Alloy"

  tcp_options {
    destination_port_range {
      min = 3100
      max = 3100
    }
  }
}

resource "oci_core_network_security_group_security_rule" "app_egress_node_exporter_bastion" {
  network_security_group_id = oci_core_network_security_group.app.id
  direction                 = "EGRESS"
  protocol                  = "6" # TCP
  destination               = oci_core_network_security_group.bastion.id
  destination_type          = "NETWORK_SECURITY_GROUP"
  stateless                 = false
  description               = "Prometheus scrape of Bastion node_exporter"

  tcp_options {
    destination_port_range {
      min = 9100
      max = 9100
    }
  }
}

resource "oci_core_network_security_group_security_rule" "app_egress_https_nat" {
  network_security_group_id = oci_core_network_security_group.app.id
  direction                 = "EGRESS"
  protocol                  = "6" # TCP
  destination               = "0.0.0.0/0"
  destination_type          = "CIDR_BLOCK"
  stateless                 = false
  description               = "Container image pulls, OS updates, and Discord/Telegram alert webhooks via NAT GW"

  tcp_options {
    destination_port_range {
      min = 443
      max = 443
    }
  }
}

resource "oci_core_network_security_group_security_rule" "app_egress_oci_services" {
  network_security_group_id = oci_core_network_security_group.app.id
  direction                 = "EGRESS"
  protocol                  = "6" # TCP
  destination               = data.oci_core_services.all_services.services[0].cidr_block
  destination_type          = "SERVICE_CIDR_BLOCK"
  stateless                 = false
  description               = "Private Object Storage backups over Service Gateway (SIN / OCI Services)"

  tcp_options {
    destination_port_range {
      min = 443
      max = 443
    }
  }
}

# Essential link-local egress for private A1 host when subnet Security List is empty
resource "oci_core_network_security_group_security_rule" "app_egress_dns_udp" {
  network_security_group_id = oci_core_network_security_group.app.id
  direction                 = "EGRESS"
  protocol                  = "17" # UDP
  destination               = "169.254.169.254/32"
  destination_type          = "CIDR_BLOCK"
  stateless                 = false
  description               = "OCI VCN DNS resolver (UDP 53)"

  udp_options {
    destination_port_range {
      min = 53
      max = 53
    }
  }
}

resource "oci_core_network_security_group_security_rule" "app_egress_dns_tcp" {
  network_security_group_id = oci_core_network_security_group.app.id
  direction                 = "EGRESS"
  protocol                  = "6" # TCP
  destination               = "169.254.169.254/32"
  destination_type          = "CIDR_BLOCK"
  stateless                 = false
  description               = "OCI VCN DNS resolver (TCP 53)"

  tcp_options {
    destination_port_range {
      min = 53
      max = 53
    }
  }
}

resource "oci_core_network_security_group_security_rule" "app_egress_ntp" {
  network_security_group_id = oci_core_network_security_group.app.id
  direction                 = "EGRESS"
  protocol                  = "17" # UDP
  destination               = "169.254.169.254/32"
  destination_type          = "CIDR_BLOCK"
  stateless                 = false
  description               = "OCI link-local NTP clock sync (UDP 123)"

  udp_options {
    destination_port_range {
      min = 123
      max = 123
    }
  }
}

resource "oci_core_network_security_group_security_rule" "app_egress_imds" {
  network_security_group_id = oci_core_network_security_group.app.id
  direction                 = "EGRESS"
  protocol                  = "6" # TCP
  destination               = "169.254.169.254/32"
  destination_type          = "CIDR_BLOCK"
  stateless                 = false
  description               = "OCI Instance Metadata Service & Instance Principal endpoint (HTTP 80)"

  tcp_options {
    destination_port_range {
      min = 80
      max = 80
    }
  }
}
