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
  description = "Create the account-wide budget 'spotguard-tf-account'. Leave false when a budget already exists in the console (no duplicates)."
  type        = bool
  default     = false
}

variable "expected_account_id" {
  description = "Account guard: Terraform refuses any other account. Set by env.sh (TF_VAR_expected_account_id = EXPECTED_ACCOUNT_ID)."
  type        = string
  default     = ""

  validation {
    condition     = var.expected_account_id == "" || can(regex("^[0-9]{12}$", var.expected_account_id))
    error_message = "expected_account_id must be empty or a 12-digit AWS account ID."
  }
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
