# Kubernetes sur Amazon EC2 Spot — projet ENSAH 2026/2027

Cluster **Amazon EKS** dont les charges applicatives tournent sur des **instances EC2 Spot**
provisionnées par **Karpenter**, avec tolérance aux interruptions, supervision
**Prometheus/Grafana** et analyse des coûts.

Binôme : ADERKANE Rida — EL ABIDI Mohamed Amine · Module Cloud Computing, DataOps & MLOps (Pr. H. ROUTAIB)

## Architecture (résumé)
- `eksctl` : cluster EKS 1.36 + 1 nœud système On-Demand (t3.large) ; pas de NAT Gateway
- Karpenter 1.15 : NodePool **spot** (prioritaire, instances c/m/r diversifiées) + NodePool **on-demand** (repli)
- Interruptions : EventBridge → SQS → Karpenter (cordon, drain, remplacement anticipé) + PDB + arrêt gracieux
- Terraform : dépôt ECR, budget AWS avec alertes, expérience AWS FIS d'interruption Spot
- Observabilité : kube-prometheus-stack, tableaux de bord Karpenter + « Spot vs On-Demand »

## Démarrage rapide
```bash
source ./env.sh                       # variables (à refaire dans chaque terminal)
./scripts/00-check-account.sh         # quotas + droit de lancer du Spot
terraform -chdir=terraform init && terraform -chdir=terraform apply
./scripts/10-create-cluster.sh        # ~20 min
./scripts/20-install-monitoring.sh
./scripts/30-install-karpenter.sh
./scripts/40-build-push-image.sh
./scripts/50-deploy-app.sh
./scripts/simulate-spot-interruption.sh && ./scripts/availability-report.sh 10m
python3 scripts/cost_analysis.py --nodes 10
./scripts/99-cleanup.sh               # ⚠️ à la fin de CHAQUE séance (--all en fin de projet)
```

## Structure
```
cluster/     configuration eksctl          karpenter/  EC2NodeClass + NodePools
app/         application Python + Dockerfile   k8s/   manifestes Kubernetes
monitoring/  valeurs Helm + tableau de bord     terraform/  ECR, budget, FIS
scripts/     déploiement, tests, coûts, nettoyage   .github/workflows/  CI
```
