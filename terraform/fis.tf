# Chaos engineering "as code": an AWS FIS experiment template that sends a REAL Spot interruption
# (2-minute notice) to 1 Spot node launched by Karpenter for this cluster.
# Start it with ./scripts/fis-interrupt.sh (AWS FIS requires the Paid plan).

data "aws_caller_identity" "current" {}

# Only FIS experiments of THIS account may assume the role (confused-deputy protection).
data "aws_iam_policy_document" "fis_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["fis.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }

    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:aws:fis:${var.region}:${data.aws_caller_identity.current.account_id}:experiment/*"]
    }
  }
}

# Least privilege: the role may ONLY interrupt Spot instances that are tagged as nodes of this
# cluster's Spot NodePool (no stop/terminate rights on anything else).
data "aws_iam_policy_document" "fis_spot" {
  statement {
    sid       = "InterruptOnlyThisClusterSpotNodes"
    actions   = ["ec2:SendSpotInstanceInterruptions"]
    resources = ["arn:aws:ec2:*:*:instance/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/karpenter.sh/nodepool"
      values   = [var.spot_nodepool_name]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/kubernetes.io/cluster/${var.cluster_name}"
      values   = ["owned"]
    }
  }

  statement {
    sid       = "ResolveTargets"
    actions   = ["ec2:DescribeInstances", "tag:GetResources"]
    resources = ["*"]
  }
}

resource "aws_iam_role" "fis" {
  count              = var.enable_fis ? 1 : 0
  name               = "${var.cluster_name}-fis-spot"
  assume_role_policy = data.aws_iam_policy_document.fis_assume.json
}

resource "aws_iam_role_policy" "fis_spot" {
  count  = var.enable_fis ? 1 : 0
  name   = "${var.cluster_name}-fis-spot-interruptions"
  role   = aws_iam_role.fis[0].id
  policy = data.aws_iam_policy_document.fis_spot.json
}

resource "aws_fis_experiment_template" "spot_interruption" {
  count       = var.enable_fis ? 1 : 0
  description = "Spot interruption of one Karpenter node of cluster ${var.cluster_name}"
  role_arn    = aws_iam_role.fis[0].arn

  stop_condition {
    source = "none"
  }

  action {
    name      = "interrupt-one-spot-node"
    action_id = "aws:ec2:send-spot-instance-interruptions"

    parameter {
      key   = "durationBeforeInterruption"
      value = "PT2M"
    }

    target {
      key   = "SpotInstances"
      value = "spot-nodes"
    }
  }

  target {
    name           = "spot-nodes"
    resource_type  = "aws:ec2:spot-instance"
    selection_mode = "COUNT(1)"

    resource_tag {
      key   = "karpenter.sh/nodepool"
      value = var.spot_nodepool_name
    }

    resource_tag {
      key   = "kubernetes.io/cluster/${var.cluster_name}"
      value = "owned"
    }

    filter {
      path   = "State.Name"
      values = ["running"]
    }
  }

  # No experiment report: FIS reports are billed separately (5 $ each).
  tags = {
    Name = "${var.cluster_name}-spot-interruption"
  }

  depends_on = [aws_iam_role_policy.fis_spot]
}
