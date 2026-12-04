terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.region
  # Refuses to plan or apply against any account other than EXPECTED_ACCOUNT_ID (env.sh exports it).
  allowed_account_ids = var.expected_account_id == "" ? null : [var.expected_account_id]

  # Every taggable resource created by Terraform carries the project cost allocation tag.
  default_tags {
    tags = {
      project    = var.project_tag
      managed-by = "terraform"
    }
  }
}
