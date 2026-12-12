terraform {
  required_version = ">= 1.5.0"

  required_providers {
    volcenginecc = {
      source  = "volcengine/volcenginecc"
      version = "= 0.0.79"
    }
  }
}

provider "volcenginecc" {
  region  = var.region
  profile = var.profile
}

locals {
  tags = [{ key = "delivery", value = var.name_prefix }]
}

resource "volcenginecc_tos_bucket" "artifact" {
  name          = var.artifact_bucket_name != "" ? var.artifact_bucket_name : "${var.name_prefix}-artifacts"
  bucket_type   = "fns"
  storage_class = "STANDARD"
  project_name  = var.project_name
  acl_grant     = { acl = "private" }
  tags          = local.tags
}

resource "volcenginecc_vpc_vpc" "main" {
  vpc_name     = "${var.name_prefix}-vpc"
  cidr_block   = var.vpc_cidr
  enable_ipv_6 = false
  project_name = var.project_name
  tags         = local.tags
}

resource "volcenginecc_vpc_subnet" "app" {
  vpc_id      = volcenginecc_vpc_vpc.main.vpc_id
  zone_id     = var.zone_id
  subnet_name = "${var.name_prefix}-app"
  cidr_block  = var.app_subnet_cidr
  tags        = local.tags
}

resource "volcenginecc_vpc_subnet" "mysql" {
  # Serialize subnet mutations within the new VPC.
  depends_on  = [volcenginecc_vpc_subnet.app]
  vpc_id      = volcenginecc_vpc_vpc.main.vpc_id
  zone_id     = var.mysql_primary_zone_id
  subnet_name = "${var.name_prefix}-mysql"
  cidr_block  = var.mysql_subnet_cidr
  tags        = local.tags
}

resource "volcenginecc_vpc_security_group" "app" {
  # Avoid concurrent VPC mutations while its subnets are being created.
  depends_on          = [volcenginecc_vpc_subnet.app, volcenginecc_vpc_subnet.mysql]
  vpc_id              = volcenginecc_vpc_vpc.main.vpc_id
  security_group_name = "${var.name_prefix}-app"
  project_name        = var.project_name
  tags                = local.tags

  # The deployment script first creates this group without business rules,
  # waits 10 seconds and checks Available before enabling application ingress.
  ingress_permissions = var.security_group_rules_ready ? [
    {
      description     = "Application traffic"
      direction       = "ingress"
      policy          = "accept"
      protocol        = "tcp"
      port_start      = var.app_port
      port_end        = var.app_port
      priority        = 1
      cidr_ip         = var.app_ingress_cidr
      prefix_list_id  = ""
      source_group_id = ""
    }
  ] : null
  # Keep the service-generated outbound rule as Optional+Computed state.
  # Explicitly recreating it can produce an unexpected rule during readback.

  lifecycle {
    precondition {
      # Reference the password so its validation also runs for the targeted
      # security-group bootstrap, before any infrastructure is created.
      condition     = var.mysql_password != ""
      error_message = "Supply a valid MySQL password before creating infrastructure."
    }
  }
}

# A launch template supplies AS instance configuration without a group/config cycle.
# EIP billing_type=3 means PostPaidByTraffic in this resource's API.
resource "volcenginecc_ecs_keypair" "app" {
  key_pair_name = "${var.name_prefix}-key"
  project_name  = var.project_name
  tags          = local.tags
}

resource "volcenginecc_ecs_launch_template" "app" {
  depends_on                   = [volcenginecc_vpc_subnet.app, volcenginecc_vpc_subnet.mysql]
  launch_template_name         = "${var.name_prefix}-launch"
  launch_template_project_name = var.project_name
  launch_template_tags         = local.tags

  launch_template_version = {
    image_id                      = var.image_id
    instance_charge_type          = "PostPaid"
    instance_name                 = "${var.name_prefix}-ecs"
    instance_type_id              = var.ecs_instance_type
    key_pair_name                 = volcenginecc_ecs_keypair.app.key_pair_name
    keep_image_credential         = false
    project_name                  = var.project_name
    security_enhancement_strategy = "Active"
    spot_strategy                 = "NoSpot"
    version_description           = "Initial delivery"
    vpc_id                        = volcenginecc_vpc_vpc.main.vpc_id
    zone_id                       = var.zone_id
    tags                          = local.tags
    network_interfaces = [
      {
        security_group_ids = [volcenginecc_vpc_security_group.app.security_group_id]
        subnet_id          = volcenginecc_vpc_subnet.app.subnet_id
      }
    ]
    volumes = [
      {
        delete_with_instance            = true
        extra_performance_iops          = 0
        extra_performance_throughput_mb = 0
        extra_performance_type_id       = ""
        size                            = var.ecs_system_disk_gib
        snapshot_id                     = ""
        volume_type                     = "ESSD_PL0"
      }
    ]
    eip = {
      bandwidth             = var.eip_bandwidth_mbps
      billing_type          = var.eip_billing_type
      isp                   = "BGP"
      release_with_instance = true
    }
  }
}

resource "volcenginecc_autoscaling_scaling_group" "app" {
  depends_on              = [volcenginecc_vpc_subnet.app, volcenginecc_vpc_subnet.mysql, volcenginecc_ecs_keypair.app]
  scaling_group_name      = "${var.name_prefix}-as"
  subnet_ids              = [volcenginecc_vpc_subnet.app.subnet_id]
  min_instance_number     = var.min_instances
  desire_instance_number  = var.desired_instances
  max_instance_number     = var.max_instances
  default_cooldown        = 300
  health_check_type       = "ECS"
  scaling_mode            = "release"
  multi_az_policy         = "PRIORITY"
  is_enable_scaling_group = true
  launch_template_id      = volcenginecc_ecs_launch_template.app.launch_template_id
  launch_template_version = "Default"
  project_name            = var.project_name
  tags                    = local.tags

  lifecycle {
    # Preserve capacity changes made by the operations controller after creation.
    ignore_changes = [desire_instance_number]
    precondition {
      condition = (
        var.min_instances <= var.desired_instances &&
        var.desired_instances <= var.max_instances
      )
      error_message = "AS capacity must satisfy min_instances <= desired_instances <= max_instances."
    }
  }
}

resource "volcenginecc_rdsmysql_allow_list" "app" {
  allow_list_name = "${var.name_prefix}-mysql"
  allow_list_type = "IPv4"
  user_allow_list = [var.app_subnet_cidr]
  project_name    = var.project_name
}

# MySQL does not depend on AS, its launch template or any scaled ECS instance.
resource "volcenginecc_rdsmysql_instance" "main" {
  depends_on             = [volcenginecc_vpc_subnet.app, volcenginecc_vpc_subnet.mysql]
  instance_name          = "${var.name_prefix}-mysql"
  instance_type          = var.mysql_instance_type
  db_engine_version      = var.mysql_engine_version
  storage_type           = "CloudESSD_PL0"
  storage_space          = var.mysql_storage_gib
  vpc_id                 = volcenginecc_vpc_vpc.main.vpc_id
  subnet_id              = volcenginecc_vpc_subnet.mysql.subnet_id
  super_account_name     = var.mysql_admin_user
  super_account_password = var.mysql_password
  lower_case_table_names = "1"
  port                   = 3306
  allow_list_ids         = [volcenginecc_rdsmysql_allow_list.app.allow_list_id]
  deletion_protection    = "Enabled"
  project_name           = var.project_name
  tags                   = local.tags

  charge_detail = {
    charge_type = "PostPaid"
    auto_renew  = false
    number      = 1
  }
  nodes = concat([
    {
      zone_id   = var.mysql_primary_zone_id
      node_spec = var.mysql_node_spec
      node_type = "Primary"
    }
    ], var.mysql_instance_type == "DoubleNode" ? [
    {
      zone_id   = var.mysql_secondary_zone_id
      node_spec = var.mysql_node_spec
      node_type = "Secondary"
    }
  ] : [])

  lifecycle {
    precondition {
      condition     = var.mysql_instance_type != "DoubleNode" || length(trimspace(var.mysql_secondary_zone_id)) > 0
      error_message = "DoubleNode requires an explicitly selected mysql_secondary_zone_id."
    }
  }
}
