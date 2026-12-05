# One EC2 instance that installs the CloudDesk agent at first boot and starts reporting.
#
# Security choices:
# - The agent key is stored as an SSM SecureString (encrypted with the AWS-managed key,
#   free), NOT in user data: user data is readable by anyone with ec2:DescribeInstanceAttribute.
#   Only this instance's role may read its own key.
# - IMDSv2 only, encrypted root disk, no inbound ports unless ssh_cidr_blocks is set.
# - Outbound is HTTPS only (packages, pip, and the CloudDesk API).
# - The agent runs as an unprivileged system user under a hardened systemd unit.

locals {
  ami_parameter = var.architecture == "arm64" ? "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64" : "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
  key_parameter = "/clouddesk/agents/${var.name}/agent-key"
  # Lets CloudDesk's AWS discovery show this instance as "monitored".
  tags = merge(var.extra_tags, { Name = var.name, "clouddesk:server" = var.name })
}

data "aws_ssm_parameter" "al2023" {
  count = var.ami_id == null ? 1 : 0
  name  = local.ami_parameter
}

data "aws_vpc" "default" {
  count   = var.subnet_id == null ? 1 : 0
  default = true
}

data "aws_subnets" "default" {
  count = var.subnet_id == null ? 1 : 0
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default[0].id]
  }
  filter {
    name   = "default-for-az"
    values = ["true"]
  }
}

data "aws_subnet" "selected" {
  id = coalesce(var.subnet_id, try(sort(data.aws_subnets.default[0].ids)[0], null))
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}
data "aws_partition" "current" {}

# --- The agent key, encrypted at rest -----------------------------------------------------

resource "aws_ssm_parameter" "agent_key" {
  name        = local.key_parameter
  description = "CloudDesk agent key for ${var.name}"
  type        = "SecureString" # encrypted with the AWS-managed aws/ssm key (no KMS charge)
  tier        = "Standard"     # free
  value       = var.agent_key
  tags        = local.tags
}

# --- IAM: the instance may read its own key, nothing else -------------------------------

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "agent" {
  name_prefix        = "clouddesk-${substr(var.name, 0, 20)}-"
  assume_role_policy = data.aws_iam_policy_document.assume.json
  tags               = local.tags
}

data "aws_iam_policy_document" "read_key" {
  statement {
    actions   = ["ssm:GetParameter"]
    resources = ["arn:${data.aws_partition.current.partition}:ssm:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:parameter${local.key_parameter}"]
  }
}

resource "aws_iam_role_policy" "read_key" {
  name   = "read-own-agent-key"
  role   = aws_iam_role.agent.id
  policy = data.aws_iam_policy_document.read_key.json
}

resource "aws_iam_role_policy_attachment" "ssm_core" {
  count      = var.enable_ssm_session_manager ? 1 : 0
  role       = aws_iam_role.agent.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "agent" {
  name_prefix = "clouddesk-${substr(var.name, 0, 20)}-"
  role        = aws_iam_role.agent.name
  tags        = local.tags
}

# --- Network ---------------------------------------------------------------------------

resource "aws_security_group" "agent" {
  name_prefix = "clouddesk-${substr(var.name, 0, 20)}-"
  description = "CloudDesk agent host: HTTPS out, optional SSH in"
  vpc_id      = data.aws_subnet.selected.vpc_id
  tags        = local.tags

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_vpc_security_group_egress_rule" "https_v4" {
  security_group_id = aws_security_group.agent.id
  description       = "HTTPS to CloudDesk, package mirrors and AWS APIs"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_vpc_security_group_egress_rule" "https_v6" {
  security_group_id = aws_security_group.agent.id
  description       = "HTTPS over IPv6"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv6         = "::/0"
}

resource "aws_vpc_security_group_ingress_rule" "ssh" {
  for_each          = toset(var.ssh_cidr_blocks)
  security_group_id = aws_security_group.agent.id
  description       = "SSH"
  ip_protocol       = "tcp"
  from_port         = 22
  to_port           = 22
  cidr_ipv4         = each.value
}

# --- The instance -----------------------------------------------------------------------

resource "aws_instance" "agent" {
  ami                    = coalesce(var.ami_id, try(data.aws_ssm_parameter.al2023[0].insecure_value, null))
  instance_type          = var.instance_type
  subnet_id              = data.aws_subnet.selected.id
  vpc_security_group_ids = [aws_security_group.agent.id]
  iam_instance_profile   = aws_iam_instance_profile.agent.name
  key_name               = var.key_name
  monitoring             = false # detailed CloudWatch monitoring costs money; the agent covers it

  user_data = templatefile("${path.module}/user_data.sh.tftpl", {
    api_url             = trimsuffix(var.clouddesk_api_url, "/")
    agent_package       = var.agent_package
    agent_key_parameter = aws_ssm_parameter.agent_key.name
  })
  user_data_replace_on_change = true

  metadata_options {
    http_tokens                 = "required" # IMDSv2 only
    http_endpoint               = "enabled"
    http_put_response_hop_limit = 1
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = var.root_volume_size_gb
    encrypted             = true
    delete_on_termination = true
  }

  # t3/t4g "unlimited" mode can bill for extra CPU credits; standard never does.
  credit_specification {
    cpu_credits = "standard"
  }

  tags        = local.tags
  volume_tags = local.tags

  lifecycle {
    ignore_changes = [ami] # don't replace the instance every time a new AMI is published
  }

  depends_on = [aws_iam_role_policy.read_key]
}
