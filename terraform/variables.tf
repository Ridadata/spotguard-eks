variable "region" {
  description = "Région AWS (identique à AWS_DEFAULT_REGION dans env.sh)"
  type        = string
  default     = "us-east-1"
}

variable "cluster_name" {
  description = "Nom du cluster EKS (identique à CLUSTER_NAME dans env.sh)"
  type        = string
  default     = "spot-k8s-ensah"
}

variable "alert_email" {
  description = "Adresse e-mail qui reçoit les alertes de budget"
  type        = string
}

variable "monthly_budget_usd" {
  description = "Budget mensuel maximal (USD) avant alerte"
  type        = number
  default     = 20
}

variable "enable_fis" {
  description = "Créer le modèle d'expérience AWS FIS (nécessite le Paid plan)"
  type        = bool
  default     = true
}

variable "spot_nodepool_name" {
  description = "Nom du NodePool Karpenter Spot (tag karpenter.sh/nodepool des instances ciblées par FIS)"
  type        = string
  default     = "spot"
}
