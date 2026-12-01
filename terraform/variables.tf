variable "region" {
  description = "AWS region (same as AWS_DEFAULT_REGION in env.sh)"
  type        = string
  default     = "us-east-1"
}

variable "cluster_name" {
  description = "EKS cluster name (same as CLUSTER_NAME in env.sh)"
  type        = string
  default     = "spot-k8s-ensah"
}

variable "project_tag" {
  description = "Value of the 'project' cost allocation tag (same as PROJECT_TAG in env.sh)"
  type        = string
  default     = "ensah-spot-k8s"
}

variable "alert_emails" {
  description = "Addresses that receive the budget alerts: yours AND the AWS account owner's"
  type        = list(string)

  validation {
    condition = (
      length(var.alert_emails) >= 2 &&
      length(var.alert_emails) <= 10 &&
      alltrue([for e in var.alert_emails : can(regex("^[^@ ]+@[^@ ]+\\.[^@ ]+$", e))])
    )
    error_message = "Provide 2 to 10 valid e-mail addresses (at least yours and the account owner's)."
  }
}

variable "monthly_budget_usd" {
  description = "Account-wide monthly budget (USD). Agree on it with the owner: their usual spend + the project."
  type        = number
  default     = 20
}

variable "enable_project_budget" {
  description = "Also create a budget filtered on the 'project' tag (the owner must activate that cost allocation tag first)"
  type        = bool
  default     = false
}

variable "project_budget_usd" {
  description = "Monthly budget (USD) for the resources tagged project=<project_tag>"
  type        = number
  default     = 10
}

variable "enable_fis" {
  description = "Create the AWS FIS experiment template (requires the Paid plan)"
  type        = bool
  default     = true
}

variable "spot_nodepool_name" {
  description = "Name of the Karpenter Spot NodePool (karpenter.sh/nodepool tag of the instances FIS may target)"
  type        = string
  default     = "spot"
}
