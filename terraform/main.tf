# Ressources "socle" du projet, indépendantes du cycle de vie du cluster :
#   - un dépôt ECR pour l'image Docker de l'application
#   - un budget AWS avec alertes e-mail (garde-fou financier)

resource "aws_ecr_repository" "app" {
  name                 = "${var.cluster_name}/spot-demo"
  image_tag_mutability = "MUTABLE"
  force_delete         = true # permet "terraform destroy" même s'il reste des images

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Conserver uniquement les 5 images les plus récentes"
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

resource "aws_budgets_budget" "monthly" {
  name         = "${var.cluster_name}-budget"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  # Avec des crédits AWS, le coût "net" reste à 0 $ : on suit donc le coût brut (crédits exclus),
  # sinon l'alerte ne se déclencherait jamais.
  cost_types {
    include_credit = false
    include_refund = false
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 50
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.alert_email]
  }
}
