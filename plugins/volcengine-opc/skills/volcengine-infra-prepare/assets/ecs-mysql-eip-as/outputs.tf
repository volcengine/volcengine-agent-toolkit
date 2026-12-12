output "region" {
  value = var.region
}

output "tos_bucket" {
  value = volcenginecc_tos_bucket.artifact.name
}

output "tos_endpoint" {
  value = volcenginecc_tos_bucket.artifact.extranet_endpoint
}

output "vpc_id" {
  value = volcenginecc_vpc_vpc.main.vpc_id
}

output "app_subnet_id" {
  value = volcenginecc_vpc_subnet.app.subnet_id
}

output "mysql_subnet_id" {
  value = volcenginecc_vpc_subnet.mysql.subnet_id
}

output "security_group_id" {
  value = volcenginecc_vpc_security_group.app.security_group_id
}

output "launch_template_id" {
  value = volcenginecc_ecs_launch_template.app.launch_template_id
}

output "scaling_group_id" {
  value = volcenginecc_autoscaling_scaling_group.app.scaling_group_id
}

output "scaling_group_status" {
  value = volcenginecc_autoscaling_scaling_group.app.lifecycle_state
}

output "scaling_group_observed_instance_count" {
  value       = volcenginecc_autoscaling_scaling_group.app.total_instance_count
  description = "Provider readback at apply time; AS instance creation may still be running."
}

output "mysql_instance_id" {
  value = volcenginecc_rdsmysql_instance.main.instance_id
}

output "mysql_primary_zone_id" {
  value = var.mysql_primary_zone_id
}

output "mysql_secondary_zone_id" {
  value = var.mysql_instance_type == "DoubleNode" ? var.mysql_secondary_zone_id : null
}

output "mysql_instance_type" {
  value = var.mysql_instance_type
}

output "mysql_private_addresses" {
  value = [
    for address in coalesce(volcenginecc_rdsmysql_instance.main.address_objects, []) : {
      host = address.domain
      ip   = address.ip_address
      port = address.port
    } if address.network_type == "Private"
  ]
}

output "mysql_admin_user" {
  value = var.mysql_admin_user
}
