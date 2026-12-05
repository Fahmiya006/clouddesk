output "instance_id" {
  description = "EC2 instance ID."
  value       = aws_instance.agent.id
}

output "private_ip" {
  description = "Private IP address."
  value       = aws_instance.agent.private_ip
}

output "public_ip" {
  description = "Public IP address (if the subnet assigns one)."
  value       = aws_instance.agent.public_ip
}

output "agent_key_parameter" {
  description = "SSM parameter holding the agent key (SecureString)."
  value       = aws_ssm_parameter.agent_key.name
}

output "clouddesk_tag" {
  description = "Add this tag to the server in CloudDesk to link it to the instance in AWS discovery."
  value       = "aws-${aws_instance.agent.id}"
}
