variable "name" {
  description = "Host name. Also the Name tag and part of the SSM parameter path."
  type        = string
}

variable "instance_type" {
  description = "EC2 instance type (t3.micro is Free Tier eligible)."
  type        = string
  default     = "t3.micro"
}

variable "architecture" {
  description = "x86_64 or arm64. Must match the instance type (t4g.* are arm64)."
  type        = string
  default     = "x86_64"

  validation {
    condition     = contains(["x86_64", "arm64"], var.architecture)
    error_message = "architecture must be x86_64 or arm64."
  }
}

variable "ami_id" {
  description = "AMI to use. Default: the latest Amazon Linux 2023 for the architecture."
  type        = string
  default     = null
}

variable "root_volume_size_gb" {
  description = "Root disk size in GB (gp3, encrypted). The Free Tier includes 30 GB in total."
  type        = number
  default     = 8
}

variable "subnet_id" {
  description = "Subnet for the instance. Default: the first subnet of the default VPC. Needs outbound HTTPS."
  type        = string
  default     = null
}

variable "key_name" {
  description = "EC2 key pair for SSH. Leave empty and use SSM Session Manager instead."
  type        = string
  default     = null
}

variable "ssh_cidr_blocks" {
  description = "CIDRs allowed on port 22. Empty = no inbound rules."
  type        = list(string)
  default     = []
}

variable "enable_ssm_session_manager" {
  description = "Attach AmazonSSMManagedInstanceCore (shell access from the AWS console, no SSH)."
  type        = bool
  default     = true
}

variable "clouddesk_api_url" {
  description = "Base URL of CloudDesk (https://...), without /api/v1."
  type        = string
}

variable "agent_key" {
  description = "This server's CloudDesk agent key (cd_agent_...)."
  type        = string
  sensitive   = true

  validation {
    condition     = startswith(var.agent_key, "cd_agent_")
    error_message = "Missing or invalid agent key: add one per host in agent_keys (it starts with cd_agent_)."
  }
}

variable "agent_package" {
  description = "pip requirement for the agent, e.g. git+https://github.com/you/clouddesk.git#subdirectory=agent"
  type        = string
}

variable "extra_tags" {
  description = "Extra tags for this host's resources."
  type        = map(string)
  default     = {}
}
