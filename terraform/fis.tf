# Chaos engineering "as code" : modèle d'expérience AWS FIS qui envoie une VRAIE
# interruption Spot (préavis de 2 minutes) à 1 nœud Spot lancé par Karpenter.
# Lancement : ./scripts/fis-interrupt.sh   (AWS FIS n'est disponible qu'avec le Paid plan)

data "aws_iam_policy_document" "fis_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["fis.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "fis" {
  count              = var.enable_fis ? 1 : 0
  name               = "${var.cluster_name}-fis-spot"
  assume_role_policy = data.aws_iam_policy_document.fis_assume.json
}

resource "aws_iam_role_policy_attachment" "fis_ec2" {
  count      = var.enable_fis ? 1 : 0
  role       = aws_iam_role.fis[0].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSFaultInjectionSimulatorEC2Access"
}

resource "aws_fis_experiment_template" "spot_interruption" {
  count       = var.enable_fis ? 1 : 0
  description = "Interruption Spot d'un noeud Karpenter du cluster ${var.cluster_name}"
  role_arn    = aws_iam_role.fis[0].arn

  stop_condition {
    source = "none"
  }

  action {
    name      = "interrompre-un-noeud-spot"
    action_id = "aws:ec2:send-spot-instance-interruptions"

    parameter {
      key   = "durationBeforeInterruption"
      value = "PT2M"
    }

    target {
      key   = "SpotInstances"
      value = "noeuds-spot"
    }
  }

  target {
    name           = "noeuds-spot"
    resource_type  = "aws:ec2:spot-instance"
    selection_mode = "COUNT(1)"

    resource_tag {
      key   = "karpenter.sh/nodepool"
      value = var.spot_nodepool_name
    }

    filter {
      path   = "State.Name"
      values = ["running"]
    }
  }

  tags = {
    Name = "${var.cluster_name}-spot-interruption"
  }

  depends_on = [aws_iam_role_policy_attachment.fis_ec2]
}
