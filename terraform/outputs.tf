output "ecr_repository_url" {
  description = "ECR repository URL (the scripts also look it up by name with the AWS CLI)"
  value       = aws_ecr_repository.app.repository_url
}

output "budget_names" {
  description = "Budgets created by Terraform (empty when the budgets live in the console)"
  value       = concat(aws_budgets_budget.monthly[*].name, aws_budgets_budget.project[*].name)
}

output "fis_template_id" {
  description = "FIS experiment template ID (empty when enable_fis = false)"
  value       = try(aws_fis_experiment_template.spot_interruption[0].id, "")
}
