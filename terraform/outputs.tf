output "ecr_repository_url" {
  description = "URL du dépôt ECR (utilisée par scripts/40-build-push-image.sh)"
  value       = aws_ecr_repository.app.repository_url
}

output "budget_name" {
  value = aws_budgets_budget.monthly.name
}

output "fis_template_id" {
  description = "Identifiant du modèle FIS (vide si enable_fis = false)"
  value       = try(aws_fis_experiment_template.spot_interruption[0].id, "")
}
