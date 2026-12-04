# Project "foundation" resources, independent from the cluster life cycle (they survive each session):
#   - an ECR repository for the application image
#   - optional AWS budgets with e-mail alerts (skip them if budgets already exist in the console)

resource "aws_ecr_repository" "app" {
  name                 = "${var.cluster_name}/spot-demo"
  image_tag_mutability = "MUTABLE"
  force_delete         = true # lets "terraform destroy" succeed even if images remain

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep only the 5 most recent images"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 5
      }
      action = {
        type = "expire"
      }
    }]
  })
}

# Account-wide budget: catches EVERY cost, including untaggable ones (public IPv4, data transfer).
# Disable it (enable_account_budget = false) when an equivalent budget already exists in the console.
resource "aws_budgets_budget" "monthly" {
  count        = var.enable_account_budget ? 1 : 0
  name         = "${var.cluster_name}-tf-account" # never the same name as a console budget
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  # With AWS credits the "net" cost stays at $0: track the gross cost (credits excluded),
  # otherwise the alert would never fire.
  cost_types {
    include_credit = false
    include_refund = false
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 50
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = var.alert_emails
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = var.alert_emails
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = var.alert_emails
  }

  lifecycle {
    precondition {
      condition     = length(var.alert_emails) > 0
      error_message = "alert_emails must list at least one address when enable_account_budget = true."
    }
  }
}

# Optional project-only budget: isolates this project's spend from any other workload of the account.
# Requires the "project" cost allocation tag to be activated (Billing > Cost allocation tags).
resource "aws_budgets_budget" "project" {
  count        = var.enable_project_budget ? 1 : 0
  name         = "${var.cluster_name}-tf-project"
  budget_type  = "COST"
  limit_amount = tostring(var.project_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_filter {
    name   = "TagKeyValue"
    values = [format("user:project$%s", var.project_tag)] # TagKeyValue format: user:<key>$<value>
  }

  cost_types {
    include_credit = false
    include_refund = false
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 50
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = var.alert_emails
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = var.alert_emails
  }

  lifecycle {
    precondition {
      condition     = length(var.alert_emails) > 0
      error_message = "alert_emails must list at least one address when enable_project_budget = true."
    }
  }
}
