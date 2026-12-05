# CloudDesk on AWS: EC2 instances that install and register the CloudDesk agent at boot.
#
#   1. In CloudDesk, add one server per instance (Servers > Add server, or
#      Settings > AWS & Terraform). Copy each agent key (shown once).
#   2. cp terraform.tfvars.example terraform.tfvars, fill it in.
#   3. terraform init && terraform apply
#
# Within ~2 minutes of boot, each instance reports to CloudDesk and turns "online".
# Everything here fits the AWS Free Tier: t3.micro, 8 GB gp3, no NAT gateway, no load
# balancer, no detailed monitoring, Parameter Store standard tier.

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = merge(var.tags, {
      "managed-by" = "terraform"
      "app"        = "clouddesk"
    })
  }
}

module "agent_host" {
  source   = "./modules/clouddesk-agent-host"
  for_each = var.hosts

  name                       = each.key
  instance_type              = coalesce(each.value.instance_type, var.default_instance_type)
  architecture               = coalesce(each.value.architecture, "x86_64")
  root_volume_size_gb        = coalesce(each.value.root_volume_size_gb, 8)
  subnet_id                  = each.value.subnet_id
  key_name                   = each.value.key_name
  extra_tags                 = each.value.tags != null ? each.value.tags : {}
  clouddesk_api_url          = var.clouddesk_api_url
  agent_key                  = lookup(var.agent_keys, each.key, "")
  agent_package              = var.agent_package
  ssh_cidr_blocks            = var.ssh_cidr_blocks
  enable_ssm_session_manager = var.enable_ssm_session_manager
}

# --- Optional: a read-only IAM user for CloudDesk's "Connect AWS account" -------------
# Lets CloudDesk list EC2 instances and RDS databases (Settings > AWS & Terraform).
# Off by default. The secret ends up in the Terraform state, so prefer creating the
# key by hand in the IAM console if your state is not stored securely.

data "aws_iam_policy_document" "discovery" {
  statement {
    sid    = "CloudDeskReadOnlyDiscovery"
    effect = "Allow"
    actions = [
      "ec2:DescribeInstances",
      "ec2:DescribeRegions",
      "rds:DescribeDBInstances",
      "cloudwatch:GetMetricData",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_user" "discovery" {
  count = var.create_readonly_discovery_user ? 1 : 0
  name  = "clouddesk-readonly-discovery"
}

resource "aws_iam_user_policy" "discovery" {
  count  = var.create_readonly_discovery_user ? 1 : 0
  name   = "clouddesk-readonly-discovery"
  user   = aws_iam_user.discovery[0].name
  policy = data.aws_iam_policy_document.discovery.json
}

resource "aws_iam_access_key" "discovery" {
  count = var.create_readonly_discovery_user ? 1 : 0
  user  = aws_iam_user.discovery[0].name
}
