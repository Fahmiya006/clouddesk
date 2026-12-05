# CloudDesk on AWS with Terraform

Creates EC2 instances that install the CloudDesk agent at first boot and start reporting
to your CloudDesk. Everything fits the AWS Free Tier (t3.micro, 8 GB gp3, no NAT gateway,
no load balancer, no detailed monitoring, SSM Parameter Store standard tier).

```
infra/terraform/
  versions.tf                 Terraform + AWS provider versions, optional S3 backend
  main.tf                     provider, one module per host, optional read-only IAM user
  variables.tf                inputs (validated)
  outputs.tf                  instance IDs/IPs, SSM shell commands, discovery key
  terraform.tfvars.example    copy to terraform.tfvars
  modules/clouddesk-agent-host/
    main.tf                   SSM key, IAM role, security group, EC2 instance
    variables.tf / outputs.tf
    user_data.sh.tftpl        boot script: Python 3.11, venv, agent, systemd unit
```

## Use it

1. In CloudDesk, add one server per instance (**Servers > Add server**, or **Settings >
   AWS & Terraform > Monitor** next to a discovered instance). Copy each agent key: it is
   shown once.
2. `cp terraform.tfvars.example terraform.tfvars` and fill in your CloudDesk URL, the
   `agent_package` pip source (your repo's `agent/` folder), the hosts and their keys.
3. Run:
   ```bash
   terraform init
   terraform plan
   terraform apply
   ```
4. About two minutes after boot each server turns **online** in CloudDesk, and AWS
   discovery shows the instance as **Monitored** (the instance carries the EC2 tag
   `clouddesk:server = <name>`).
5. `terraform destroy` removes everything and stops all charges.

## What the boot script does (Amazon Linux 2023)

1. `dnf install python3.11 python3.11-pip git` (the agent needs Python 3.10+).
2. Creates the unprivileged `clouddesk-agent` user.
3. `pip install` the agent into `/opt/clouddesk-agent/venv`.
4. Reads the agent key from SSM Parameter Store (IMDSv2 for the region) into
   `/etc/clouddesk-agent/agent.key` (mode 0640, group `clouddesk-agent`).
5. Installs the same hardened systemd unit as `agent/deploy/clouddesk-agent.service`
   and starts it.

Log: `/var/log/clouddesk-agent-install.log`. Status: `systemctl status clouddesk-agent`.
Open a shell without SSH: `terraform output ssm_session_commands`.

## Security

- The agent key never appears in user data (readable with `ec2:DescribeInstanceAttribute`):
  it is an SSM **SecureString**, and each instance's role can read only its own parameter.
- IMDSv2 only, encrypted root disk, `cpu_credits = "standard"` (no surprise bills).
- No inbound ports unless you set `ssh_cidr_blocks`. Outbound is HTTPS only.
- Terraform state contains the agent keys (and the discovery secret, if you create that
  user). Keep state in an encrypted S3 bucket (see `versions.tf`) and never commit
  `terraform.tfvars` or `*.tfstate` (both are git-ignored).

## Read-only discovery user (optional)

Set `create_readonly_discovery_user = true` to create an IAM user with only
`ec2:DescribeInstances`, `ec2:DescribeRegions`, `rds:DescribeDBInstances` and
`cloudwatch:GetMetricData`. Then:

```bash
terraform output discovery_access_key_id
terraform output -raw discovery_secret_access_key
```

Paste them in **Settings > AWS & Terraform > Connect AWS account**. CloudDesk uses the
keys for that one request and never stores them.
