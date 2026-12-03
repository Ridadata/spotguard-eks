variable "region" {
  description = "AWS region (same as AWS_DEFAULT_REGION in env.sh)"
  type        = string
  default     = "us-east-1"
}

variable "cluster_name" {
  description = "EKS cluster name (same as CLUSTER_NAME in env.sh)"
  type        = string
  default     = "spotguard"
}

variable "project_tag" {
  description = "Value of the 'project' cost allocation tag (same as PROJECT_TAG in env.sh)"
  type        = string
  default     = "spotguard"
}

variable "alert_emails" {
  description = "Addresses that receive the budget alerts (needed only when a budget is enabled)"
  type        = list(string)
  default     = []

  validation {
    condition = (
      length(var.alert_emails) <= 10 &&
      alltrue([for e in var.alert_emails : can(regex("^[^@ ]+@[^@ ]+\\.[^@ ]+$", e))])
    )
    error_message = "Provide at most 10 valid e-mail addresses."
  }
}

variable "enable_account_budget" {
  description = "Create the account-wide budget. Set false if you already created one in the console (no duplicates)."
  type        = bool
  default     = true
}

variable "monthly_budget_usd" {
  description = "Account-wide monthly budget (USD), measured on the cost BEFORE credits"
  type        = number
  default     = 20
}

variable "enable_project_budget" {
  description = "Also create a budget filtered on the 'project' tag (activate that cost allocation tag first)"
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
