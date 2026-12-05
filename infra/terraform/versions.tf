terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # Recommended for teams: keep state in S3 (encrypted, versioned) instead of on a laptop.
  # The state contains the agent keys. Uncomment and fill in after creating the bucket.
  # backend "s3" {
  #   bucket       = "my-terraform-state-bucket"
  #   key          = "clouddesk/agents.tfstate"
  #   region       = "us-east-1"
  #   encrypt      = true
  #   use_lockfile = true
  # }
}
