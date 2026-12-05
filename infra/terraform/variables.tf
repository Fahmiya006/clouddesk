variable "aws_region" {
  description = "AWS region for the instances, e.g. us-east-1."
  type        = string
  default     = "us-east-1"
}

variable "clouddesk_api_url" {
  description = "Your CloudDesk URL, without /api/v1 (e.g. https://clouddesk.example.com). Must be https."
  type        = string

  validation {
    condition     = can(regex("^https://[^/]+", var.clouddesk_api_url)) && !endswith(var.clouddesk_api_url, "/api/v1")
    error_message = "Use the https:// base URL of CloudDesk, without /api/v1."
  }
}

variable "agent_package" {
  description = <<-EOT
    What pip installs on each instance: the agent/ folder of your CloudDesk repository.
    Example: git+https://github.com/YOUR_USER/clouddesk.git@main#subdirectory=agent
    (a public repo, or a URL with a read-only deploy token for a private one).
  EOT
  type        = string

  validation {
    condition     = length(trimspace(var.agent_package)) > 0 && !can(regex("[\"'`$;|&<>\\s]", var.agent_package))
    error_message = "agent_package must be a single pip requirement without quotes, spaces or shell characters."
  }
}

variable "hosts" {
  description = <<-EOT
    The instances to create, keyed by name (the name you gave the server in CloudDesk).
    Every field is optional: { "web-1" = {}, "db-1" = { instance_type = "t3.small" } }
  EOT
  type = map(object({
    instance_type       = optional(string)
    architecture        = optional(string) # x86_64 (t3.*) or arm64 (t4g.*)
    root_volume_size_gb = optional(number)
    subnet_id           = optional(string) # default: a subnet of the default VPC
    key_name            = optional(string) # EC2 key pair, only if you want SSH
    tags                = optional(map(string))
  }))

  validation {
    condition     = alltrue([for name in keys(var.hosts) : can(regex("^[a-zA-Z0-9][a-zA-Z0-9-]{0,40}$", name))])
    error_message = "Host names may use letters, digits and dashes (max 41 characters)."
  }
}

variable "agent_keys" {
  description = "Agent key (cd_agent_...) for each host, same names as var.hosts. Stored encrypted in SSM Parameter Store."
  type        = map(string)
  sensitive   = true

  validation {
    condition     = alltrue([for k in values(var.agent_keys) : startswith(k, "cd_agent_")])
    error_message = "Every agent key starts with cd_agent_. Create one per server in CloudDesk."
  }
}

variable "default_instance_type" {
  description = "Instance type when a host doesn't set one. t3.micro is Free Tier eligible."
  type        = string
  default     = "t3.micro"
}

variable "ssh_cidr_blocks" {
  description = "Networks allowed to SSH in (port 22). Empty = no inbound access at all (use SSM Session Manager)."
  type        = list(string)
  default     = []
}

variable "enable_ssm_session_manager" {
  description = "Attach AmazonSSMManagedInstanceCore so you can open a shell from the AWS console without SSH."
  type        = bool
  default     = true
}

variable "create_readonly_discovery_user" {
  description = "Create a read-only IAM user + access key for CloudDesk's AWS discovery."
  type        = bool
  default     = false
}

variable "tags" {
  description = "Tags added to every resource."
  type        = map(string)
  default     = {}
}
