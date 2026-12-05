output "instances" {
  description = "Each host's instance ID, IPs, and the CloudDesk tag that links it in AWS discovery."
  value = {
    for name, host in module.agent_host : name => {
      instance_id   = host.instance_id
      private_ip    = host.private_ip
      public_ip     = host.public_ip
      clouddesk_tag = host.clouddesk_tag
      install_log   = "/var/log/clouddesk-agent-install.log"
    }
  }
}

output "ssm_session_commands" {
  description = "Open a shell on each instance without SSH (needs the AWS CLI + Session Manager plugin)."
  value = var.enable_ssm_session_manager ? {
    for name, host in module.agent_host : name => "aws ssm start-session --region ${var.aws_region} --target ${host.instance_id}"
  } : {}
}

output "discovery_access_key_id" {
  description = "Access key ID of the read-only discovery user (if created)."
  value       = try(aws_iam_access_key.discovery[0].id, null)
}

output "discovery_secret_access_key" {
  description = "Secret of the read-only discovery user. Show with: terraform output -raw discovery_secret_access_key"
  value       = try(aws_iam_access_key.discovery[0].secret, null)
  sensitive   = true
}

output "discovery_policy_json" {
  description = "The read-only IAM policy CloudDesk needs, if you prefer to create the user yourself."
  value       = data.aws_iam_policy_document.discovery.json
}
