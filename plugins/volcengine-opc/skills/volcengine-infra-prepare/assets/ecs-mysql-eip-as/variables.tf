variable "name_prefix" {
  type        = string
  description = "Unique prefix for this delivery; use a new directory/state for another delivery."
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,30}$", var.name_prefix))
    error_message = "Use 3-31 lowercase letters, digits or hyphens, starting with a letter."
  }
}

variable "region" {
  type        = string
  default     = "cn-beijing"
  description = "Volcengine region."
}

variable "profile" {
  type        = string
  description = "Existing authorized ve CLI profile; not an AccessKey."
}

variable "project_name" {
  type    = string
  default = "default"
}

variable "artifact_bucket_name" {
  type        = string
  default     = ""
  description = "New private TOS bucket name; empty uses <name_prefix>-artifacts."
}

variable "zone_id" {
  type        = string
  default     = "cn-beijing-a"
  description = "AZ for ECS/AS; select one supporting the chosen ECS specification."
}

variable "mysql_primary_zone_id" {
  type        = string
  description = "Explicitly selected MySQL primary AZ; independent of the ECS/AS zone."
  validation {
    condition     = length(trimspace(var.mysql_primary_zone_id)) > 0
    error_message = "Select the MySQL primary AZ for this delivery."
  }
}

variable "mysql_secondary_zone_id" {
  type        = string
  default     = ""
  description = "Required only for an explicitly selected DoubleNode instance."
}

variable "vpc_cidr" {
  type    = string
  default = "10.77.0.0/16"
}

variable "app_subnet_cidr" {
  type    = string
  default = "10.77.1.0/24"
}

variable "mysql_subnet_cidr" {
  type    = string
  default = "10.77.2.0/24"
}

variable "image_id" {
  type        = string
  description = "Official Linux image in the selected region; align its OS, architecture and Python runtime with the application package."
  validation {
    condition     = can(regex("^image-[a-z0-9]+$", var.image_id))
    error_message = "Replace image_id with a real official image ID for your region."
  }
}

variable "ecs_instance_type" {
  type        = string
  default     = "ecs.g4i.large"
  description = "Example ECS specification; actual inventory depends on the selected AZ."
}

variable "ecs_system_disk_gib" {
  type    = number
  default = 40
}

variable "security_group_rules_ready" {
  type        = bool
  default     = false
  description = "Controlled by terraform_apply.py after a 10-second wait and an Available status query."
}

variable "app_port" {
  type    = number
  default = 80
}

variable "app_ingress_cidr" {
  type        = string
  default     = "0.0.0.0/0"
  description = "Allowed application clients. Only app_port is opened; SSH is not opened."
}

variable "eip_bandwidth_mbps" {
  type    = number
  default = 5
}

variable "eip_billing_type" {
  type        = number
  default     = 3
  description = "Launch template enum: 2=billed by bandwidth, 3=billed by traffic."
  validation {
    condition     = contains([2, 3], var.eip_billing_type)
    error_message = "Use 2 for bandwidth billing or 3 for traffic billing."
  }
}

variable "min_instances" {
  type    = number
  default = 0
}

variable "desired_instances" {
  type    = number
  default = 1
}

variable "max_instances" {
  type    = number
  default = 10
}

variable "mysql_instance_type" {
  type        = string
  default     = "SingleNode"
  description = "Default single-node MySQL; choose DoubleNode explicitly for high availability."
  validation {
    condition     = contains(["SingleNode", "DoubleNode"], var.mysql_instance_type)
    error_message = "Use SingleNode or DoubleNode."
  }
}

variable "mysql_engine_version" {
  type    = string
  default = "MySQL_8_0"
}

variable "mysql_node_spec" {
  type        = string
  default     = "rds.mysql.c.s.1c2g"
  description = "Specification per MySQL node; the default instance has one primary node."
}

variable "mysql_storage_gib" {
  type    = number
  default = 100
}

variable "mysql_admin_user" {
  type    = string
  default = "opcadmin"
}

variable "mysql_password" {
  type        = string
  sensitive   = true
  description = "Supply through TF_VAR_mysql_password or Terraform's hidden prompt; do not write to tfvars."
  validation {
    condition     = length(var.mysql_password) >= 8 && length(var.mysql_password) <= 32
    error_message = "MySQL password must contain 8-32 characters."
  }
  validation {
    condition     = can(regex("^[A-Za-z0-9!@#$%^&*()_+=,.&?|/-]+$", var.mysql_password))
    error_message = "MySQL password contains characters outside the service's allowed letters, digits and special characters."
  }
  validation {
    condition = (
      (can(regex("[A-Z]", var.mysql_password)) ? 1 : 0) +
      (can(regex("[a-z]", var.mysql_password)) ? 1 : 0) +
      (can(regex("[0-9]", var.mysql_password)) ? 1 : 0) +
      (can(regex("[!@#$%^&*()_+=,.&?|/-]", var.mysql_password)) ? 1 : 0)
    ) >= 3
    error_message = "MySQL password must include at least three of uppercase letters, lowercase letters, digits and allowed special characters."
  }
}
