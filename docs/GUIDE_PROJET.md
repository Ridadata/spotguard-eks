# Projet n°2 — Configurer des clusters Kubernetes sur Amazon EC2 Spot

**ENSAH — Filière Ingénierie des Données — Module Cloud Computing, DataOps & MLOps — 2026/2027**

**Encadrant :** Pr. H. ROUTAIB · **Binôme :** ADERKANE Rida · EL ABIDI Mohamed Amine

**Livrables :** rapport · présentation · vidéo d'implémentation

> Ce document contient tout ce qu'il faut pour livrer le projet : notions à maîtriser, architecture, code complet (configurations, application, scripts, Terraform, CI), protocole de tests, analyse des coûts, plan du rapport, déroulé de la présentation, scénario de la vidéo, répartition du binôme et préparation de la soutenance.
> Versions, commandes et prix vérifiés le **30/11/2026**. Revérifiez les numéros de version le jour où vous lancez le projet (liens en section 14).

---

## Sommaire

0. [L'essentiel en une minute](#0-lessentiel-en-une-minute)
1. [Cahier des charges et critères de réussite](#1-cahier-des-charges-et-critères-de-réussite)
2. [Notions à maîtriser](#2-notions-à-maîtriser)
3. [Architecture retenue](#3-architecture-retenue)
4. [Préparer le compte AWS et le poste de travail](#4-préparer-le-compte-aws-et-le-poste-de-travail)
5. [Mise en œuvre pas à pas (phases 0 à 9)](#5-mise-en-œuvre-pas-à-pas)
6. [Tableaux de résultats à remplir](#6-tableaux-de-résultats-à-remplir)
7. [Le rapport : plan détaillé et textes de départ](#7-le-rapport--plan-détaillé-et-textes-de-départ)
8. [La présentation : diapositive par diapositive](#8-la-présentation--diapositive-par-diapositive)
9. [La vidéo d'implémentation : scénario minuté](#9-la-vidéo-dimplémentation--scénario-minuté)
10. [Organisation du binôme et planning](#10-organisation-du-binôme-et-planning)
11. [Dépannage](#11-dépannage)
12. [Questions probables à la soutenance](#12-questions-probables-à-la-soutenance)
13. [Checklist finale de livraison](#13-checklist-finale-de-livraison)
14. [Références](#14-références)
- [Annexes : code source complet](#annexes--code-source-complet)

---

## 0. L'essentiel en une minute

**Ce que vous construisez.** Un cluster **Amazon EKS** dont les applications tournent sur des **instances EC2 Spot** (environ 55 à 65 % moins chères que l'On-Demand pour les types utilisés, voir §5 phase 7). Les nœuds Spot sont créés à la demande par **Karpenter**. Ce dernier reçoit les **avis d'interruption** (EventBridge → SQS), vide le nœud menacé et lance un remplaçant avant la reprise de l'instance. Si le Spot manque, il **se replie sur l'On-Demand**. Une application de démonstration conteneurisée (Docker → ECR) affiche le type de nœud qui la sert. **Prometheus/Grafana** mesurent la disponibilité et le coût. **Terraform** gère le registre ECR, le budget d'alerte et l'expérience d'interruption **AWS FIS**.

**Ordre de travail :** compte AWS → Terraform → cluster (eksctl) → supervision → Karpenter → application → tests d'interruption → analyse des coûts → rapport, slides, vidéo → nettoyage.

> ⚠️ **Cinq pièges à éviter absolument**
> 1. **Type de compte AWS.** D'après la documentation AWS de la nouvelle expérience de compte, la politique (SCP) du *Free Tier* **refuse le lancement d'instances Spot et l'API `CreateFleet`**, que Karpenter utilise pour lancer *toutes* ses instances. **AWS FIS** y est aussi réservé au *Paid plan*. Lancez `scripts/00-check-account.sh` dès le premier jour. En cas de refus, passez au **Paid plan** : vos crédits restants s'appliquent toujours aux factures.
> 2. **Quotas.** Un compte récent dispose par défaut de **5 vCPU Spot** et **5 vCPU On-Demand** (instances standard). L'architecture ci-dessous est dimensionnée pour tenir dans ces limites. Demandez quand même une augmentation dès le premier jour (§4.4).
> 3. **EKS facture 0,10 $/h même sans nœud.** Supprimez le cluster à la fin de **chaque** séance (`scripts/99-cleanup.sh`). Le recréer prend environ 25 minutes.
> 4. **Mac Apple Silicon (M1 à M4).** Construisez l'image avec `--platform linux/amd64`, sinon les pods échouent avec *exec format error*.
> 5. **Crédits et alertes de budget.** Avec des crédits, le coût *net* reste à 0 $ et une alerte classique ne se déclenche jamais. Le budget Terraform exclut donc les crédits (`include_credit = false`).

**Budget estimé.** Environ **0,28 $/h** quand tout tourne (détail en §5 phase 7). Une vingtaine d'heures de travail coûtent donc **environ 6 $**. Un cluster oublié une nuit coûte environ 3 $. Oublié un mois, il coûte environ 200 $.

---

## 1. Cahier des charges et critères de réussite

Extrait de la fiche « 44 sujets » (projet n°2, Cloud – M) : *« Concevoir et déployer un cluster Kubernetes sur des instances Amazon EC2 Spot afin d'héberger et d'orchestrer des applications conteneurisées tout en réduisant les coûts d'infrastructure cloud. »* Livrable attendu : *« un cluster Kubernetes opérationnel capable de déployer et de gérer des applications conteneurisées sur des instances Spot, avec des mécanismes de tolérance aux interruptions et une analyse des coûts. »*

| Exigence de la fiche | Réalisation dans ce projet | Preuve à montrer (rapport / vidéo) |
|---|---|---|
| Cluster Kubernetes opérationnel | EKS 1.36 créé avec eksctl (+ CloudFormation pour Karpenter) | `kubectl get nodes`, console EKS, piles CloudFormation |
| Sur instances Spot | NodePool Karpenter `spot` (variante : groupe de nœuds géré Spot) | label `karpenter.sh/capacity-type=spot`, console EC2 « Cycle de vie : spot » |
| Déployer et gérer des applications conteneurisées | Image Docker → ECR → Deployment, Service, PDB, HPA | page web de l'app, `kubectl get pods -o wide` |
| Mécanismes de tolérance aux interruptions | EventBridge→SQS→Karpenter, diversification, repli On-Demand, PDB, arrêt gracieux, composants critiques sur On-Demand | tests T2 à T5 avec disponibilité mesurée par une sonde |
| Analyse des coûts | Script Spot vs On-Demand, tableau de bord Grafana, eks-node-viewer, Cost Explorer, projection | tableaux, graphiques, économie en % |

| Outil imposé | Utilisation |
|---|---|
| Docker | Construction de l'image de l'application (`app/Dockerfile`) |
| Kubernetes | Orchestration : Deployment, Service, PodDisruptionBudget, HPA, RBAC |
| AWS CLI | Administration, quotas, SQS, FIS, prix Spot, nettoyage |
| eksctl | Création du cluster et du groupe de nœuds système |
| Terraform | ECR, budget AWS avec alertes, modèle d'expérience AWS FIS |
| Prometheus et Grafana | Métriques du cluster, de Karpenter et de l'application, tableaux de bord |
| GitHub | Dépôt du code, collaboration du binôme, CI GitHub Actions |

**Critères de réussite que vous pourrez annoncer** :
1. Les pods applicatifs tournent à 100 % sur Spot en régime normal.
2. Une interruption Spot (simulée et réelle) n'entraîne **aucune requête en échec** (disponibilité mesurée ≥ 99,9 %).
3. Le repli On-Demand puis le retour sur Spot sont automatiques.
4. L'économie mesurée sur les nœuds applicatifs dépasse 50 %.
5. Tout est reproductible (IaC + scripts) et entièrement supprimé à la fin.

---

## 2. Notions à maîtriser

*(Cette section sert de base au chapitre 1 du rapport et aux réponses de soutenance.)*

### 2.1 Les instances Spot

- **Principe.** Une instance Spot utilise la **capacité EC2 inutilisée** d'AWS, avec une remise pouvant atteindre **90 %** par rapport au tarif On-Demand. Le prix varie lentement selon l'offre et la demande ; on ne fait plus d'enchères.
- **Contrepartie.** EC2 peut **reprendre** l'instance quand il a besoin de la capacité. L'application reçoit alors un **avis d'interruption deux minutes avant**, via les métadonnées de l'instance et un événement EventBridge `EC2 Spot Instance Interruption Warning`.
- **Recommandation de rééquilibrage** (*rebalance recommendation*). C'est un signal plus précoce qui indique un **risque élevé** d'interruption. Il n'arrive pas toujours avant l'avis de deux minutes : il peut arriver en même temps.
- **Pool Spot.** Un pool est un couple (type d'instance, zone de disponibilité). Chaque pool a sa propre capacité et son propre prix. **Diversifier** les types et les zones réduit le risque d'interruption et d'indisponibilité.
- **Stratégies d'allocation.**
  - `capacity-optimized` : choisit les pools les plus profonds. C'est celle des groupes de nœuds gérés EKS.
  - `price-capacity-optimized` : choisit un pool peu cher **et** peu interrompu. C'est celle de Karpenter.
- **Quotas.** Ils s'expriment en **vCPU** par région : `L-34B43A08` pour le Spot standard, `L-1216C47A` pour l'On-Demand standard. La valeur par défaut est **5**, et AWS les ajuste avec l'usage.
- **Bonnes pratiques.** Les charges doivent être **sans état, tolérantes aux pannes, répliquées** et sans tâches longues non reprenables. On ne met pas sur Spot une base de données unique ni un contrôleur critique.

### 2.2 EKS et composants utilisés

- **Plan de contrôle géré** (API server, etcd) : il est haute disponibilité et facturé **0,10 $/h** en *standard support*. Ce coût est **fixe** : le Spot ne le réduit pas.
- **Groupe de nœuds géré** (*Managed Node Group*, MNG) : c'est un Auto Scaling Group géré par EKS. On l'utilise pour un nœud « système » **On-Demand** qui héberge Karpenter, CoreDNS, Prometheus/Grafana et la sonde.
- **EKS Pod Identity** : il donne un rôle IAM au pod Karpenter sans clé d'accès.
- **Add-ons** : VPC CNI, CoreDNS, kube-proxy, `eks-pod-identity-agent` et `metrics-server` (add-on communautaire, nécessaire au HPA).

### 2.3 Karpenter

Karpenter est un autoscaler de nœuds open source. Au lieu de redimensionner des groupes prédéfinis, il **observe les pods en attente** (*Pending*), calcule les instances adaptées et les lance directement via l'API EC2 `CreateFleet`.

| Objet | Rôle |
|---|---|
| `EC2NodeClass` | **Comment** lancer : AMI, rôle IAM, sous-réseaux, security groups, disque, tags |
| `NodePool` | **Quoi** lancer : contraintes (Spot/On-Demand, familles, tailles), limites de vCPU, poids, politique de consolidation |
| `NodeClaim` | Une instance demandée par Karpenter, reliée à un nœud Kubernetes |

Mécanismes clés pour ce projet :
- **Priorité des capacités.** Quand un NodePool autorise plusieurs types de capacité, Karpenter privilégie *reserved*, puis *spot*, puis *on-demand*. Si l'API EC2 signale une capacité indisponible, il met cette offre en cache comme indisponible pendant **3 minutes** et **se replie** sur la capacité suivante.
- **Poids des NodePools.** Le NodePool `spot` (poids 100) est essayé avant `on-demand` (poids 10). Le second sert de **repli** quand le premier est à court de capacité ou a atteint sa **limite de vCPU**.
- **Gestion des interruptions.** Elle passe par une **file SQS** alimentée par des règles **EventBridge** : avis d'interruption Spot, événements de santé AWS, changements d'état d'instance, recommandations de rééquilibrage. Sur un avis Spot, Karpenter **marque le nœud non planifiable (taint), le vide (drain) et lance un remplaçant en parallèle**. Il marque aussi le pool interrompu comme indisponible pour ne pas relancer au même endroit.
  - Karpenter **publie seulement un événement** pour une recommandation de rééquilibrage : il ne vide pas le nœud. L'AWS Node Termination Handler peut le faire, au prix de plus de remplacements de nœuds.
- **Consolidation** (`WhenEmptyOrUnderutilized`). Karpenter supprime les nœuds vides et remplace un nœud par un nœud **moins cher** quand c'est possible. Par exemple, il remplace un nœud On-Demand de repli par un nœud Spot quand la capacité Spot revient.
  - Le remplacement « Spot par un Spot moins cher » est une fonction *alpha*, désactivée par défaut. Elle exige au moins 15 types d'instances possibles.

### 2.4 Les approches possibles (comparatif pour le rapport)

| Critère | MNG Spot + Cluster Autoscaler | Nœuds autogérés (ASG) + Node Termination Handler | **Karpenter (retenu)** | EKS Auto Mode |
|---|---|---|---|---|
| Choix des instances | Liste fixe par groupe | Liste fixe (Launch Template) | Calculé par pod parmi des dizaines de types | Géré par AWS (Karpenter intégré) |
| Gestion des interruptions | Capacity Rebalancing de l'ASG | NTH (IMDS ou file SQS) | File SQS native, remplacement anticipé | Native |
| Vitesse d'ajout de nœud | Plusieurs minutes (ASG) | Plusieurs minutes | De l'ordre d'une minute | De l'ordre d'une minute |
| Repli On-Demand | Groupe On-Demand séparé | Mixed Instances Policy | Automatique (priorité + poids) | Automatique |
| Optimisation des coûts | Faible | Faible | Consolidation, price-capacity-optimized | Consolidation |
| Complexité / coût | Simple | Élevée | Moyenne (IAM, SQS) | Simple, mais supplément par instance gérée |

### 2.5 Les mécanismes de tolérance mis en œuvre

| Couche | Mécanisme | Où dans le code |
|---|---|---|
| Infrastructure | Diversification : familles c/m/r, générations ≥ 5, plusieurs zones | `karpenter/nodepools.yaml` |
| Infrastructure | Repli automatique sur On-Demand (NodePool poids 10) puis retour sur Spot (consolidation) | `karpenter/nodepools.yaml` |
| Infrastructure | Composants critiques (Karpenter, supervision, sonde) sur nœud On-Demand | `cluster/cluster.yaml`, `monitoring/kps-values.yaml` |
| Cluster | Réception des avis d'interruption (EventBridge → SQS → Karpenter), drain anticipé et remplacement en parallèle | CloudFormation Karpenter, `settings.interruptionQueue` |
| Application | 6 réplicas sans état sur ≥ 2 nœuds | `k8s/20-deployment.yaml` |
| Application | PodDisruptionBudget (`maxUnavailable: 1`) | `k8s/40-pdb.yaml` |
| Application | Arrêt gracieux : `preStop` 5 s, readiness à 503, `terminationGracePeriodSeconds: 30` (< 120 s) | `k8s/20-deployment.yaml`, `app/app.py` |
| Application | Sondes readiness et liveness | `k8s/20-deployment.yaml` |
| Validation | Sonde de disponibilité (2 req/s), expérience AWS FIS, simulation SQS | `k8s/60-prober.yaml`, `scripts/` |

---

## 3. Architecture retenue

```mermaid
flowchart TB
  dev["Poste de travail (Linux, WSL2 ou macOS)<br/>AWS CLI · eksctl · kubectl · Helm · Terraform · Docker"]
  gh["GitHub<br/>code + CI GitHub Actions"]
  dev <--> gh

  subgraph aws["Compte AWS — région us-east-1"]
    tf["Terraform<br/>ECR · Budget · modèle FIS"]
    cfn["CloudFormation (Karpenter)<br/>rôles IAM · file SQS · règles EventBridge"]
    ec2api["API EC2 CreateFleet<br/>price-capacity-optimized"]
    ecr["Amazon ECR<br/>image spot-demo"]
    eb["EventBridge"] -->|"interruption · rééquilibrage · état"| sqs["File SQS"]

    subgraph vpc["VPC eksctl — 2 zones, sous-réseaux publics, sans NAT Gateway"]
      subgraph eks["Cluster EKS 1.36 — plan de contrôle géré par AWS"]
        subgraph sys["Groupe système On-Demand — 1 × t3.large"]
          karp["Karpenter"]
          mon["Prometheus + Grafana"]
          probe["Sonde (2 req/s)"]
        end
        subgraph spot["NodePool spot — poids 100 — limite 4 vCPU"]
          s1["Nœud Spot .large<br/>3 pods spot-demo"]
          s2["Nœud Spot .large<br/>3 pods spot-demo"]
        end
        subgraph od["NodePool on-demand — repli, poids 10 — limite 2 vCPU"]
          o1["Nœud On-Demand<br/>seulement si nécessaire"]
        end
      end
    end
  end

  dev --> tf
  dev --> cfn
  dev -->|"eksctl · helm · kubectl"| karp
  dev -->|"docker push"| ecr
  sqs --> karp
  karp --> ec2api
  ec2api --> s1
  ec2api --> s2
  ec2api -.-> o1
  ecr -.->|"pull"| s1
  probe --> s1
  probe --> s2
  mon -.->|"scrape"| karp
```

**Déroulement d'une interruption Spot** (figure clé du rapport et de la présentation) :

```mermaid
sequenceDiagram
  autonumber
  participant EC2 as Amazon EC2 (Spot)
  participant EB as EventBridge
  participant Q as File SQS
  participant K as Karpenter
  participant N as Nœud Spot interrompu
  participant R as Nœud de remplacement
  participant S as Service spot-demo
  EC2->>EB: Avis d'interruption (2 minutes avant la reprise)
  EB->>Q: Message "EC2 Spot Instance Interruption Warning"
  Q->>K: Lecture du message
  K->>K: Pool (type, zone) marqué indisponible
  K->>N: Taint et cordon (plus aucun nouveau pod)
  par Remplacement anticipé
    K->>EC2: CreateFleet (autre pool Spot, sinon On-Demand)
    EC2-->>R: Instance lancée, nœud Ready (environ 1 minute)
  and Drain respectant le PDB
    K->>N: Évictions une par une (maxUnavailable = 1)
    N->>S: preStop 5 s puis readiness 503, le pod quitte le Service
  end
  S->>R: Pods recréés et Ready sur le nouveau nœud
  EC2->>N: Reprise de l'instance
  Note over S: La sonde mesure la disponibilité (objectif 100 %)
```

> Les deux diagrammes sont en Mermaid. GitHub les affiche directement. Pour le rapport et les slides, exportez-les en PNG ou SVG depuis https://mermaid.live.

### 3.1 Choix de conception (à justifier dans le rapport)

| Décision | Choix | Alternatives | Justification |
|---|---|---|---|
| Plateforme Kubernetes | Amazon EKS | kubeadm ou k3s sur EC2 | Plan de contrôle géré et haute disponibilité, intégration IAM et Spot. Coût fixe : 0,10 $/h |
| Création du cluster | eksctl (YAML déclaratif) | Terraform (module EKS), console | Outil officiel EKS imposé par la fiche, une seule commande |
| Nœuds Spot | Karpenter 1.15 | MNG Spot + Cluster Autoscaler ; ASG + NTH | Provisionnement rapide sans groupes figés, diversification automatique, gestion native des interruptions, consolidation |
| Repli | 2ᵉ NodePool On-Demand de poids 10 | Un NodePool unique `spot + on-demand` | Repli explicite, limite de vCPU séparée (quotas), facile à démontrer |
| Nœud système | 1 × t3.large On-Demand | Fargate, 2 nœuds | Les composants critiques ne sont jamais interrompus. Tient dans le quota de 5 vCPU |
| Réseau | VPC eksctl sans NAT Gateway, nœuds en sous-réseaux publics | NAT Gateway + sous-réseaux privés | Économie (NAT facturée à l'heure et au Go). En production : sous-réseaux privés |
| Région | us-east-1 | eu-west-3 (Paris) | Prix les plus bas et le plus de pools Spot. La latence n'a pas d'importance pour la démo |
| Registre d'images | Amazon ECR (Terraform) | Docker Hub, GHCR | Accès par IAM (aucun secret), pas de limite de téléchargement |
| Supervision | kube-prometheus-stack (Helm) | CloudWatch Container Insights, Amazon Managed Prometheus | Open source, demandé par la fiche, gratuit hors ressources |
| IaC hors cluster | Terraform | CloudFormation | Demandé par la fiche. ECR, budget et FIS vivent indépendamment du cluster |
| Test d'interruption | AWS FIS + injection dans la file SQS | Attendre une vraie interruption | FIS = test réel de bout en bout. SQS = gratuit, instantané, rejouable |

### 3.2 Dimensionnement face aux quotas par défaut

| Élément | vCPU | Quota concerné (défaut 5) |
|---|---|---|
| Nœud système t3.large (On-Demand) | 2 | On-Demand : 2 |
| NodePool `on-demand` (repli), limite | 2 | On-Demand : 2 + 2 = **4 ≤ 5** |
| NodePool `spot`, limite (2 nœuds `.large`) | 4 | Spot : **4 ≤ 5** |
| Application : 6 pods × 500 m CPU | 3 | Un nœud `.large` (≈ 1,8 vCPU libre) accueille **3 pods**, donc **2 nœuds Spot** exactement |

> **Quotas augmentés (par exemple 16 vCPU Spot et 16 vCPU On-Demand).** Passez le groupe système à 2 nœuds et `replicas=2` pour Karpenter. Mettez la limite `spot` à 12 et `instance-cpu` à `["2","4"]`. Les remplaçants d'interruption seront alors **directement Spot**. Avec les quotas par défaut, le remplaçant passe par le **repli On-Demand** puis revient sur Spot par consolidation, ce qui fait une très bonne démonstration.

---

## 4. Préparer le compte AWS et le poste de travail

### 4.1 Compte AWS

1. **Compte** : un compte personnel (avec les crédits de bienvenue) **au Paid plan**, à cause du piège n°1. Les crédits restants continuent de s'appliquer.
2. **Sécurité** : activez la MFA sur le compte root. Ne travaillez **jamais** en root. Créez un utilisateur IAM (ou un accès IAM Identity Center) avec `AdministratorAccess` et des clés d'accès pour la CLI. Ne commitez jamais ces clés.
3. **CLI** : `aws configure` (région `us-east-1`, sortie `json`), puis `aws sts get-caller-identity`.
4. **Binôme** : chaque membre a son propre utilisateur IAM. Une seule personne crée le cluster par séance. eksctl ajoute automatiquement l'identité du créateur comme administrateur du cluster. Pour donner l'accès à l'autre membre, utilisez une *access entry* :
   ```bash
   aws eks create-access-entry --cluster-name "$CLUSTER_NAME" --principal-arn arn:aws:iam::<COMPTE>:user/<binome>
   aws eks associate-access-policy --cluster-name "$CLUSTER_NAME" --principal-arn arn:aws:iam::<COMPTE>:user/<binome> \
     --policy-arn arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy --access-scope type=cluster
   ```

### 4.2 Outils (sous Windows : utilisez **WSL2 Ubuntu** + Docker Desktop avec l'intégration WSL)

| Outil | Version conseillée | Vérification |
|---|---|---|
| AWS CLI | v2 récente (≥ 2.36.21) | `aws --version` |
| eksctl | ≥ 0.230 (dernière : 0.232.0) | `eksctl version` |
| kubectl | 1.35, 1.36 ou 1.37 (± 1 version mineure du cluster) | `kubectl version --client` |
| Helm | ≥ 3.8 (support OCI) ou Helm 4 | `helm version` |
| Terraform | ≥ 1.6 (provider AWS ~> 6.0) | `terraform version` |
| Docker | récent, avec BuildKit / buildx | `docker version` |
| jq, gettext (`envsubst`), git, curl | — | `envsubst --version` |
| Python 3.10+ avec `boto3` et `matplotlib` | — | `pip install boto3 matplotlib` |
| eks-node-viewer (facultatif, très visuel) | 0.7.x | `eks-node-viewer --help` |

Installation rapide sous Linux ou WSL2 (vérifiez les commandes officielles de chaque outil) :
```bash
# AWS CLI v2
curl -sSLo awscliv2.zip "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" && unzip -q awscliv2.zip && sudo ./aws/install --update
# eksctl
curl -sSL "https://github.com/eksctl-io/eksctl/releases/latest/download/eksctl_Linux_amd64.tar.gz" | tar xz -C /tmp && sudo mv /tmp/eksctl /usr/local/bin/
# kubectl 1.36
curl -sSLO "https://dl.k8s.io/release/v1.36.0/bin/linux/amd64/kubectl" && sudo install -m 0755 kubectl /usr/local/bin/kubectl
# Helm
curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash
# Terraform (dépôt apt officiel HashiCorp)
wget -O- https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/hashicorp.list
# outils divers
sudo apt-get update && sudo apt-get install -y terraform jq gettext-base unzip git python3-pip
# eks-node-viewer (nécessite Go) — ou binaire depuis github.com/awslabs/eks-node-viewer/releases
go install github.com/awslabs/eks-node-viewer/cmd/eks-node-viewer@latest
```
Sous macOS : `brew install awscli eksctl kubectl helm jq gettext`, puis `brew tap hashicorp/tap && brew install hashicorp/tap/terraform` (le Terraform de Homebrew « core » est resté en 1.5) et `brew tap aws/tap && brew install eks-node-viewer`.

### 4.3 Vérifier le compte (jour 1)

```bash
source ./env.sh
./scripts/00-check-account.sh
```
Résultat attendu : les deux quotas (On-Demand et Spot standard) s'affichent, puis `OK : les instances Spot sont autorisées sur ce compte.`

### 4.4 Demander une augmentation des quotas (jour 1, sans attendre)

```bash
aws service-quotas request-service-quota-increase --service-code ec2 --quota-code L-34B43A08 --desired-value 16   # Spot standard
aws service-quotas request-service-quota-increase --service-code ec2 --quota-code L-1216C47A --desired-value 16   # On-Demand standard
aws service-quotas list-requested-service-quota-change-history --service-code ec2 --query 'RequestedQuotas[].[QuotaName,DesiredValue,Status]' --output table
```
Justification à donner si on vous la demande : *« Projet universitaire : cluster Kubernetes de démonstration sur instances Spot, 4 à 6 instances de 2 vCPU pendant quelques heures. »* Si la demande est refusée ou en attente, le projet fonctionne quand même avec les quotas par défaut (§3.2).

### 4.5 Dépôt GitHub du binôme

```
spot-k8s-ensah/
├── README.md               env.sh               .gitignore
├── .github/workflows/ci.yaml
├── app/                    app.py · Dockerfile · .dockerignore
├── cluster/                cluster.yaml · nodegroup-spot-mng.yaml (variante)
├── karpenter/              nodepools.yaml
├── k8s/                    00-namespace … 90-load.yaml
├── monitoring/             kps-values.yaml · gen_dashboard.py · dashboard-spot.json
├── terraform/              versions.tf · variables.tf · main.tf · fis.tf · outputs.tf · terraform.tfvars.example
├── scripts/                00-check-account … 99-cleanup.sh · cost_analysis.py · tests
└── results/                (ignoré par Git) journaux de la sonde, CSV, graphiques
```
Méthode de travail : branche `main` protégée, une branche par fonctionnalité (`feat/karpenter`, `feat/app`, …) et des *pull requests* relues par l'autre membre. La CI (phase 8) doit être verte avant de fusionner. Les commits des deux membres sont visibles dans l'historique, ce qui prouve le travail en binôme.

> Le contenu de **tous** les fichiers se trouve dans les phases ci-dessous et dans les **annexes**.

---

## 5. Mise en œuvre pas à pas

> Toutes les commandes se lancent **depuis la racine du dépôt**, après `source ./env.sh`, dans un terminal Bash (Linux, WSL2 ou macOS). Chaque phase indique **quoi capturer** pour le rapport et la vidéo (📸).

### Phase 0 — Variables d'environnement

**`env.sh`**

```bash
# env.sh — variables communes du projet.
# Usage (dans CHAQUE nouveau terminal, depuis la racine du dépôt) :  source ./env.sh

export AWS_DEFAULT_REGION="us-east-1"   # région la moins chère et avec le plus de capacité Spot
export AWS_PARTITION="aws"
export CLUSTER_NAME="spot-k8s-ensah"    # court : sert à nommer rôles IAM, file SQS, piles CloudFormation
export K8S_VERSION="1.36"               # version EKS (standard support) compatible Karpenter >= 1.13
export KARPENTER_NAMESPACE="kube-system"
export KARPENTER_VERSION="1.15.3"       # vérifier la dernière version sur https://karpenter.sh
export ENABLE_ZONAL_SHIFT="true"
export IMAGE_TAG="1.0.0"

export AWS_ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
export TEMPOUT="$(mktemp)"
# Version figée de l'AMI EKS AL2023 : évite que Karpenter remplace les nœuds ("drift")
# à chaque nouvelle AMI publiée pendant le projet.
export ALIAS_VERSION="$(aws ssm get-parameter --name "/aws/service/eks/optimized-ami/${K8S_VERSION}/amazon-linux-2023/x86_64/standard/recommended/image_id" --query Parameter.Value | xargs aws ec2 describe-images --query 'Images[0].Name' --image-ids | sed -E 's/^.*(v[[:digit:]]+).*$/\1/')"

echo "Compte=${AWS_ACCOUNT_ID}  Région=${AWS_DEFAULT_REGION}  Cluster=${CLUSTER_NAME}"
echo "K8s=${K8S_VERSION}  Karpenter=${KARPENTER_VERSION}  AMI=al2023@${ALIAS_VERSION}"
```


```bash
chmod +x scripts/*.sh
source ./env.sh      # affiche le compte, la région, les versions et l'alias d'AMI (ex. al2023@v20261120)
```

### Phase 1 — Terraform : registre ECR, budget d'alerte, modèle AWS FIS

**`terraform/versions.tf`**

```hcl
terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project    = "ensah-spot-k8s"
      managed-by = "terraform"
    }
  }
}
```

**`terraform/variables.tf`**

```hcl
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
```

**`terraform/main.tf`**

```hcl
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
```

**`terraform/fis.tf`**

```hcl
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
```

**`terraform/outputs.tf`**

```hcl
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
```

**`terraform/terraform.tfvars.example`**

```hcl
# Copier en terraform.tfvars (fichier ignoré par Git) puis adapter
region             = "us-east-1"
cluster_name       = "spot-k8s-ensah"
alert_email        = "votre.adresse@exemple.com"
monthly_budget_usd = 20
enable_fis         = true # false si votre compte n'a pas accès à AWS FIS
```


```bash
cp terraform/terraform.tfvars.example terraform/terraform.tfvars   # puis renseignez alert_email
terraform -chdir=terraform init
terraform -chdir=terraform plan -out tfplan
terraform -chdir=terraform apply tfplan
terraform -chdir=terraform output
```
Vérifications : dans la console, le budget apparaît sous **Billing and Cost Management → Budgets**, le dépôt sous **ECR → Private repositories**, et le modèle sous **FIS → Experiment templates**.
📸 Sortie de `terraform apply`, budget dans la console.

> Si `aws_fis_experiment_template` échoue parce que le service n'est pas disponible sur votre compte, mettez `enable_fis = false` dans `terraform.tfvars` et utilisez la simulation SQS (test T2).
> Travail en binôme : l'état Terraform est **local** (`terraform.tfstate`, non versionné). Une seule personne lance Terraform. En amélioration possible, citez un *backend* S3 partagé.

### Phase 2 — Infrastructure Karpenter et cluster EKS (≈ 20 min)

**`cluster/cluster.yaml`**

```yaml
# cluster/cluster.yaml — configuration eksctl (modèle rendu par envsubst dans scripts/10-create-cluster.sh)
apiVersion: eksctl.io/v1alpha5
kind: ClusterConfig

metadata:
  name: ${CLUSTER_NAME}
  region: ${AWS_DEFAULT_REGION}
  version: "${K8S_VERSION}"
  tags:
    karpenter.sh/discovery: ${CLUSTER_NAME}   # Karpenter retrouve sous-réseaux et security groups grâce à ce tag
    project: ensah-spot-k8s                   # tag de répartition des coûts (Cost Explorer)

# Le scheduler remplit d'abord les nœuds existants (cohérent avec la consolidation de Karpenter)
kubeSchedulerConfig:
  nodeResourcesFit:
    scoringStrategy:
      type: MostAllocated

vpc:
  nat:
    gateway: Disable   # pas de NAT Gateway (facturée à l'heure) : les nœuds vont dans les sous-réseaux publics

iam:
  withOIDC: true
  podIdentityAssociations:            # rôle IAM du contrôleur Karpenter via EKS Pod Identity
  - namespace: "${KARPENTER_NAMESPACE}"
    serviceAccountName: karpenter
    roleName: ${CLUSTER_NAME}-karpenter
    permissionPolicyARNs:
    - arn:${AWS_PARTITION}:iam::${AWS_ACCOUNT_ID}:policy/KarpenterControllerNodeLifecyclePolicy-${CLUSTER_NAME}
    - arn:${AWS_PARTITION}:iam::${AWS_ACCOUNT_ID}:policy/KarpenterControllerIAMIntegrationPolicy-${CLUSTER_NAME}
    - arn:${AWS_PARTITION}:iam::${AWS_ACCOUNT_ID}:policy/KarpenterControllerEKSIntegrationPolicy-${CLUSTER_NAME}
    - arn:${AWS_PARTITION}:iam::${AWS_ACCOUNT_ID}:policy/KarpenterControllerInterruptionPolicy-${CLUSTER_NAME}
    - arn:${AWS_PARTITION}:iam::${AWS_ACCOUNT_ID}:policy/KarpenterControllerResourceDiscoveryPolicy-${CLUSTER_NAME}
    - arn:${AWS_PARTITION}:iam::${AWS_ACCOUNT_ID}:policy/KarpenterControllerZonalShiftPolicy-${CLUSTER_NAME}

# Autorise les nœuds lancés par Karpenter (rôle KarpenterNodeRole) à rejoindre le cluster
iamIdentityMappings:
- arn: "arn:${AWS_PARTITION}:iam::${AWS_ACCOUNT_ID}:role/KarpenterNodeRole-${CLUSTER_NAME}"
  username: system:node:{{EC2PrivateDNSName}}
  groups:
  - system:bootstrappers
  - system:nodes

# Groupe "système" stable (On-Demand) : Karpenter, CoreDNS, Prometheus/Grafana, sonde de test.
# Les applications iront sur les nœuds Spot créés par Karpenter.
managedNodeGroups:
- name: system-od
  instanceType: t3.large          # 2 vCPU / 8 Gio
  amiFamily: AmazonLinux2023
  desiredCapacity: 1              # passer à 2 (et Karpenter replicas=2) si votre quota On-Demand >= 8 vCPU
  minSize: 1
  maxSize: 2
  volumeSize: 30
  volumeType: gp3
  labels:
    role: system
  tags:
    project: ensah-spot-k8s

zonalShiftConfig:
  enabled: ${ENABLE_ZONAL_SHIFT}

addons:
- name: eks-pod-identity-agent
- name: metrics-server            # add-on communautaire EKS (nécessaire pour le HPA)
```

**`scripts/10-create-cluster.sh`**

```bash
#!/usr/bin/env bash
# Phase 2 — Infrastructure Karpenter (CloudFormation) puis cluster EKS (eksctl). Durée : ~20 min.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${CLUSTER_NAME:?lancez avant : source ./env.sh}"

echo "1/3 Pile CloudFormation Karpenter : rôles IAM, file SQS d'interruption, règles EventBridge…"
curl -fsSL "https://raw.githubusercontent.com/aws/karpenter-provider-aws/v${KARPENTER_VERSION}/website/content/en/preview/getting-started/getting-started-with-karpenter/cloudformation.yaml" \
  > "${TEMPOUT}"
aws cloudformation deploy \
  --stack-name "Karpenter-${CLUSTER_NAME}" \
  --template-file "${TEMPOUT}" \
  --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides "ClusterName=${CLUSTER_NAME}"

echo "2/3 Création du cluster EKS (15 à 20 min)…"
envsubst '${CLUSTER_NAME} ${AWS_DEFAULT_REGION} ${K8S_VERSION} ${KARPENTER_NAMESPACE} ${AWS_PARTITION} ${AWS_ACCOUNT_ID} ${ENABLE_ZONAL_SHIFT}' \
  < cluster/cluster.yaml > cluster/cluster.rendered.yaml
eksctl create cluster -f cluster/cluster.rendered.yaml

echo "3/3 Vérification"
kubectl get nodes -L role,eks.amazonaws.com/capacityType,node.kubernetes.io/instance-type,topology.kubernetes.io/zone
kubectl get pods -A
```


```bash
./scripts/10-create-cluster.sh
```
Ce que fait le script :
1. La pile **CloudFormation officielle de Karpenter** (téléchargée à la version exacte) crée :
   - le rôle des nœuds `KarpenterNodeRole-<cluster>`,
   - les 6 politiques IAM du contrôleur,
   - la **file SQS** `<cluster>`,
   - **5 règles EventBridge** : interruption Spot, rééquilibrage, changement d'état d'instance, événements AWS Health, interruption de réservation de capacité.
2. eksctl crée ensuite :
   - le VPC (dans us-east-1, eksctl retient **2 zones** par défaut),
   - le plan de contrôle,
   - l'association Pod Identity du contrôleur Karpenter,
   - le nœud système `t3.large` On-Demand,
   - les add-ons.

Vérifications :
```bash
kubectl get nodes -L role,eks.amazonaws.com/capacityType,node.kubernetes.io/instance-type,topology.kubernetes.io/zone
# NAME                            STATUS  ...  ROLE    CAPACITYTYPE  INSTANCE-TYPE  ZONE
# ip-192-168-xx-xx.ec2.internal   Ready   ...  system  ON_DEMAND     t3.large       us-east-1x
kubectl -n kube-system get pods            # aws-node, coredns (x2), kube-proxy, eks-pod-identity-agent, metrics-server
aws eks describe-cluster --name "$CLUSTER_NAME" --query 'cluster.[status,version]' --output text   # ACTIVE  1.36
aws cloudformation list-stacks --stack-status-filter CREATE_COMPLETE --query "StackSummaries[?contains(StackName,'$CLUSTER_NAME')].StackName"
```
📸 Console EKS (vue d'ensemble du cluster), les 3 piles CloudFormation (Karpenter, cluster, groupe de nœuds), sortie de `kubectl get nodes`.

### Phase 3 — Supervision : Prometheus + Grafana

**`monitoring/kps-values.yaml`**

```yaml
# kube-prometheus-stack — valeurs pour un petit cluster de démonstration.
# Tous les composants de supervision restent sur le nœud système On-Demand (role=system) :
# une interruption Spot ne doit pas faire perdre les métriques qui la mesurent.
alertmanager:
  enabled: false

grafana:
  defaultDashboardsTimezone: browser
  nodeSelector:
    role: system

prometheusOperator:
  nodeSelector:
    role: system

prometheus:
  prometheusSpec:
    nodeSelector:
      role: system
    retention: 2d
    scrapeInterval: 15s
    resources:
      requests:
        cpu: 200m
        memory: 512Mi
      limits:
        memory: 1536Mi
    # Collecter TOUS les ServiceMonitor/PodMonitor du cluster (Karpenter, application spot-demo)
    serviceMonitorSelectorNilUsesHelmValues: false
    podMonitorSelectorNilUsesHelmValues: false

kube-state-metrics:
  nodeSelector:
    role: system
  # Exporter ces labels de nœuds dans kube_node_labels (tableau de bord Spot vs On-Demand et coûts)
  metricLabelsAllowlist:
    - nodes=[karpenter.sh/capacity-type,karpenter.sh/nodepool,node.kubernetes.io/instance-type,topology.kubernetes.io/zone,eks.amazonaws.com/capacityType,role,workload]

# Plan de contrôle géré par AWS : ces composants ne sont pas accessibles sur EKS
kubeControllerManager:
  enabled: false
kubeScheduler:
  enabled: false
kubeEtcd:
  enabled: false
kubeProxy:
  enabled: false
```

**`scripts/20-install-monitoring.sh`**

```bash
#!/usr/bin/env bash
# Phase 3 — Prometheus + Grafana (kube-prometheus-stack) et tableaux de bord.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${KARPENTER_VERSION:?lancez avant : source ./env.sh}"

helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null 2>&1 || true
helm repo update
helm upgrade --install kps prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace \
  --values monitoring/kps-values.yaml --wait --timeout 15m

# Tableaux de bord : Karpenter (officiels, version figée) + "Spot vs On-Demand" du projet
BASE="https://raw.githubusercontent.com/aws/karpenter-provider-aws/v${KARPENTER_VERSION}/website/content/en/preview/getting-started/getting-started-with-karpenter"
curl -fsSL -o monitoring/karpenter-capacity-dashboard.json "${BASE}/karpenter-capacity-dashboard.json"
curl -fsSL -o monitoring/karpenter-performance-dashboard.json "${BASE}/karpenter-performance-dashboard.json"
python3 monitoring/gen_dashboard.py monitoring/dashboard-spot.json

for f in monitoring/karpenter-capacity-dashboard.json monitoring/karpenter-performance-dashboard.json monitoring/dashboard-spot.json; do
  name="grafana-$(basename "${f}" .json)"
  kubectl -n monitoring create configmap "${name}" --from-file="${f}" --dry-run=client -o yaml | kubectl apply -f -
  kubectl -n monitoring label configmap "${name}" grafana_dashboard=1 --overwrite
done

echo "Utilisateur Grafana : admin — mot de passe :"
kubectl -n monitoring get secret kps-grafana -o jsonpath='{.data.admin-password}' | base64 -d; echo
echo "Accès : kubectl -n monitoring port-forward svc/kps-grafana 3000:80   puis http://localhost:3000"
```


Le tableau de bord du projet est **généré par un script** (*dashboard as code*). Le code complet de `monitoring/gen_dashboard.py` est en **annexe C**. Le tableau contient :
- 6 indicateurs : nœuds Spot, nœuds On-Demand de repli, nœuds système, **coût horaire réel**, **coût équivalent On-Demand**, **économie en %** ;
- 6 courbes : nœuds par type de capacité, requêtes/s par type de nœud, pods disponibles et en attente, messages d'interruption reçus, nœuds perturbés par raison, nœuds créés et terminés.

```bash
./scripts/20-install-monitoring.sh
kubectl -n monitoring port-forward svc/kps-grafana 3000:80      # http://localhost:3000  (admin / mot de passe affiché)
```
Dans Grafana, ouvrez **Dashboards** :
- « ENSAH — Kubernetes sur EC2 Spot » (rempli après les phases 4 et 5),
- « Karpenter Capacity v1 », « Karpenter Performance v1 »,
- les tableaux standards « Kubernetes / Compute Resources / … ».

Pour lancer des requêtes PromQL vous-mêmes : `kubectl -n monitoring port-forward svc/kps-kube-prometheus-stack-prometheus 9090:9090`, puis ouvrez http://localhost:9090 (**Status → Targets** doit afficher les cibles `karpenter` et `spot-demo` à l'état UP après la phase 5).

> Pourquoi Prometheus reste sur le nœud système : si la supervision tournait sur Spot, l'interruption que l'on veut mesurer pourrait **effacer ses propres mesures** (stockage non persistant).

### Phase 4 — Karpenter et NodePools Spot / On-Demand

**`karpenter/nodepools.yaml`**

```yaml
# karpenter/nodepools.yaml — modèle rendu par envsubst ('${CLUSTER_NAME} ${ALIAS_VERSION}')
# 1 EC2NodeClass (comment lancer les instances) + 2 NodePools (quelles instances lancer) :
#   - "spot"      (poids 100) : capacité Spot diversifiée, utilisée en priorité
#   - "on-demand" (poids 10)  : repli automatique si le Spot est indisponible ou si la limite Spot est atteinte
apiVersion: karpenter.k8s.aws/v1
kind: EC2NodeClass
metadata:
  name: default
spec:
  role: "KarpenterNodeRole-${CLUSTER_NAME}"
  amiSelectorTerms:
    - alias: "al2023@${ALIAS_VERSION}"
  subnetSelectorTerms:
    - tags:                                   # les 2 tags doivent être présents (ET) :
        karpenter.sh/discovery: "${CLUSTER_NAME}"
        kubernetes.io/role/elb: "1"            # = sous-réseaux PUBLICS (pas de NAT Gateway dans ce projet)
  securityGroupSelectorTerms:
    - tags:
        karpenter.sh/discovery: "${CLUSTER_NAME}"
  associatePublicIPAddress: true
  blockDeviceMappings:
    - deviceName: /dev/xvda
      ebs:
        volumeSize: 20Gi
        volumeType: gp3
        encrypted: true
        deleteOnTermination: true
  tags:
    project: ensah-spot-k8s
---
apiVersion: karpenter.sh/v1
kind: NodePool
metadata:
  name: spot
spec:
  weight: 100
  template:
    metadata:
      labels:
        workload: apps
    spec:
      nodeClassRef:
        group: karpenter.k8s.aws
        kind: EC2NodeClass
        name: default
      requirements:
        - key: karpenter.sh/capacity-type
          operator: In
          values: ["spot"]
        - key: kubernetes.io/arch
          operator: In
          values: ["amd64"]
        - key: kubernetes.io/os
          operator: In
          values: ["linux"]
        - key: karpenter.k8s.aws/instance-category      # diversification : familles c, m, r ...
          operator: In
          values: ["c", "m", "r"]
        - key: karpenter.k8s.aws/instance-generation    # ... de génération 5 et plus (c5, m6i, r7a, ...)
          operator: Gt
          values: ["4"]
        - key: karpenter.k8s.aws/instance-cpu           # tailles "large" (2 vCPU) : adapté au quota de 5 vCPU
          operator: In
          values: ["2"]                                 # quota augmenté ? -> ["2", "4"]
      expireAfter: 720h
  limits:
    cpu: "4"            # <= quota "All Standard Spot Instance Requests" (5 vCPU par défaut)
  disruption:
    consolidationPolicy: WhenEmptyOrUnderutilized
    consolidateAfter: 1m
---
apiVersion: karpenter.sh/v1
kind: NodePool
metadata:
  name: on-demand
spec:
  weight: 10
  template:
    metadata:
      labels:
        workload: apps
    spec:
      nodeClassRef:
        group: karpenter.k8s.aws
        kind: EC2NodeClass
        name: default
      requirements:
        - key: karpenter.sh/capacity-type
          operator: In
          values: ["on-demand"]
        - key: kubernetes.io/arch
          operator: In
          values: ["amd64"]
        - key: kubernetes.io/os
          operator: In
          values: ["linux"]
        - key: karpenter.k8s.aws/instance-category
          operator: In
          values: ["c", "m", "r"]
        - key: karpenter.k8s.aws/instance-generation
          operator: Gt
          values: ["4"]
        - key: karpenter.k8s.aws/instance-cpu
          operator: In
          values: ["2"]
      expireAfter: 720h
  limits:
    cpu: "2"            # 2 vCPU (système) + 2 vCPU (repli) <= quota On-Demand de 5 vCPU par défaut
  disruption:
    consolidationPolicy: WhenEmptyOrUnderutilized
    consolidateAfter: 1m
```

**`scripts/30-install-karpenter.sh`**

```bash
#!/usr/bin/env bash
# Phase 4 — Contrôleur Karpenter (Helm) + EC2NodeClass + NodePools Spot / On-Demand.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${CLUSTER_NAME:?lancez avant : source ./env.sh}"

# Rôle lié au service Spot (une seule fois par compte ; l'erreur "already exists" est normale)
aws iam create-service-linked-role --aws-service-name spot.amazonaws.com >/dev/null 2>&1 || true

# Téléchargement anonyme du chart depuis la galerie publique ECR
helm registry logout public.ecr.aws >/dev/null 2>&1 || true

helm upgrade --install karpenter oci://public.ecr.aws/karpenter/karpenter \
  --version "${KARPENTER_VERSION}" \
  --namespace "${KARPENTER_NAMESPACE}" --create-namespace \
  --set "settings.clusterName=${CLUSTER_NAME}" \
  --set "settings.interruptionQueue=${CLUSTER_NAME}" \
  --set "settings.enableZonalShift=${ENABLE_ZONAL_SHIFT}" \
  --set replicas=1 \
  --set controller.resources.requests.cpu=500m \
  --set controller.resources.requests.memory=768Mi \
  --set controller.resources.limits.cpu=1 \
  --set controller.resources.limits.memory=1Gi \
  --set serviceMonitor.enabled=true \
  --wait

envsubst '${CLUSTER_NAME} ${ALIAS_VERSION}' < karpenter/nodepools.yaml | kubectl apply -f -
kubectl get ec2nodeclasses,nodepools
```


```bash
./scripts/30-install-karpenter.sh
kubectl -n kube-system get pods -l app.kubernetes.io/name=karpenter
kubectl get nodepools                                   # spot et on-demand : READY = True
kubectl get ec2nodeclass default -o jsonpath='{.status.subnets}' | jq   # uniquement les sous-réseaux PUBLICS (2 zones)
kubectl get ec2nodeclass default -o jsonpath='{.status.conditions}' | jq '.[] | {type,status}'
kubectl -n kube-system logs deploy/karpenter -c controller --tail=20
```
Points à expliquer dans le rapport :
- **Diversification.** `instance-category ∈ {c,m,r}`, génération > 4 et 2 vCPU donnent plus d'une vingtaine de types `.large` possibles (c5, c6i, c6a, c7i, m5, m6i, m7a, r5, r6i…) dans 2 zones. Cela fait de **nombreux pools Spot** parmi lesquels EC2 choisit avec *price-capacity-optimized*.
- **Limites (`limits.cpu`).** Elles servent à la fois de **garde-fou financier** et de **respect des quotas**.
- **`subnetSelectorTerms`.** Les deux tags d'un même terme sont combinés (ET), ce qui force les sous-réseaux **publics**. Sans NAT Gateway, un nœud placé dans un sous-réseau privé ne pourrait pas rejoindre le cluster.
- **AMI figée** (`al2023@vAAAAMMJJ`). Sans elle, chaque nouvelle AMI publiée déclencherait un remplacement des nœuds (*drift*) en pleine démonstration.

📸 `kubectl get nodepools,ec2nodeclasses`, extrait de `nodepools.yaml`.

### Phase 5 — Application conteneurisée : Docker → ECR → Kubernetes

L'application `spot-demo` est écrite en Python, avec la bibliothèque standard uniquement : il n'y a aucune dépendance à installer. Chaque réponse indique le pod, le nœud, **Spot ou On-Demand**, le type d'instance et la zone. L'application expose `/metrics` pour Prometheus et gère l'**arrêt gracieux** (SIGTERM → readiness 503 → arrêt). Le code complet est en **annexe A**.

**`app/Dockerfile`**

```dockerfile
# Image de l'application de démonstration (aucune dépendance externe)
# Image de base tirée de la galerie publique ECR (évite les limites de téléchargement de Docker Hub)
FROM public.ecr.aws/docker/library/python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8080

WORKDIR /app
COPY app.py .

# Utilisateur non-root (UID numérique, requis par runAsNonRoot côté Kubernetes)
USER 10001
EXPOSE 8080
CMD ["python", "/app/app.py"]
```

**`k8s/10-rbac.yaml`**

```yaml
# L'application lit les labels de SON nœud (Spot/On-Demand, type, zone) : droit minimal "get nodes".
apiVersion: v1
kind: ServiceAccount
metadata:
  name: spot-demo
  namespace: demo
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata:
  name: spot-demo-node-reader
rules:
  - apiGroups: [""]
    resources: ["nodes"]
    verbs: ["get"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata:
  name: spot-demo-node-reader
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: ClusterRole
  name: spot-demo-node-reader
subjects:
  - kind: ServiceAccount
    name: spot-demo
    namespace: demo
```

**`k8s/20-deployment.yaml`**

```yaml
# Modèle rendu par : envsubst '${ECR_REPO} ${IMAGE_TAG}' < k8s/20-deployment.yaml | kubectl apply -f -
# 6 réplicas x 500m CPU : un nœud "large" (2 vCPU) en accueille 3 -> Karpenter lance exactement 2 nœuds Spot.
apiVersion: apps/v1
kind: Deployment
metadata:
  name: spot-demo
  namespace: demo
  labels:
    app: spot-demo
spec:
  replicas: 6
  revisionHistoryLimit: 3
  selector:
    matchLabels:
      app: spot-demo
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  template:
    metadata:
      labels:
        app: spot-demo
    spec:
      serviceAccountName: spot-demo
      terminationGracePeriodSeconds: 30     # largement < 120 s (préavis d'interruption Spot)
      nodeSelector:
        workload: apps                      # uniquement sur les nœuds créés par Karpenter (Spot ou repli On-Demand)
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: app
          image: ${ECR_REPO}:${IMAGE_TAG}
          imagePullPolicy: IfNotPresent
          ports:
            - name: http
              containerPort: 8080
          env:
            - name: POD_NAME
              valueFrom:
                fieldRef:
                  fieldPath: metadata.name
            - name: NODE_NAME
              valueFrom:
                fieldRef:
                  fieldPath: spec.nodeName
          resources:
            requests:
              cpu: 500m
              memory: 64Mi
            limits:
              memory: 128Mi
          readinessProbe:
            httpGet:
              path: /readyz
              port: http
            periodSeconds: 2
            failureThreshold: 1
          livenessProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 10
            failureThreshold: 3
          lifecycle:
            preStop:
              sleep:
                seconds: 5                  # laisse le temps au Service de retirer le pod avant SIGTERM
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
```

**`k8s/30-service.yaml`**

```yaml
apiVersion: v1
kind: Service
metadata:
  name: spot-demo
  namespace: demo
  labels:
    app: spot-demo
spec:
  type: ClusterIP
  selector:
    app: spot-demo
  ports:
    - name: http
      port: 80
      targetPort: http
```

**`k8s/40-pdb.yaml`**

```yaml
# Au plus 1 pod indisponible à la fois pendant un drain (interruption Spot, consolidation...)
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: spot-demo
  namespace: demo
spec:
  maxUnavailable: 1
  selector:
    matchLabels:
      app: spot-demo
```

**`k8s/50-podmonitor.yaml`**

```yaml
# Prometheus (kube-prometheus-stack) collecte /metrics de chaque pod spot-demo toutes les 15 s
apiVersion: monitoring.coreos.com/v1
kind: PodMonitor
metadata:
  name: spot-demo
  namespace: demo
spec:
  selector:
    matchLabels:
      app: spot-demo
  podMetricsEndpoints:
    - port: http
      path: /metrics
      interval: 15s
```

**`k8s/60-prober.yaml`**

```yaml
# Sonde de disponibilité : 2 requêtes/s vers le Service, depuis le nœud système (jamais interrompu).
# Analyse : ./scripts/availability-report.sh 15m
apiVersion: v1
kind: Pod
metadata:
  name: prober
  namespace: demo
  labels:
    app: prober
spec:
  nodeSelector:
    role: system
  restartPolicy: Always
  securityContext:
    runAsNonRoot: true
    runAsUser: 65534
  containers:
    - name: probe
      image: public.ecr.aws/docker/library/busybox:1.37
      command: ["/bin/sh", "-c"]
      args:
        - |
          echo "Sonde : 2 req/s vers http://spot-demo.demo.svc.cluster.local/"
          while true; do
            if out=$(wget -q -O- -T 2 http://spot-demo.demo.svc.cluster.local/ 2>/dev/null); then
              echo "$(date -u +%H:%M:%S) OK $out"
            else
              echo "$(date -u +%H:%M:%S) ERREUR"
            fi
            sleep 0.5
          done
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
```


Les manifestes `k8s/00-namespace.yaml`, `k8s/70-hpa.yaml`, `k8s/80-inflate.yaml` et `k8s/90-load.yaml` sont en **annexe D**.

**`scripts/40-build-push-image.sh`**

```bash
#!/usr/bin/env bash
# Phase 5a — Construction de l'image Docker (linux/amd64) et envoi vers Amazon ECR.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${IMAGE_TAG:?lancez avant : source ./env.sh}"

ECR_REPO="$(terraform -chdir=terraform output -raw ecr_repository_url)"
aws ecr get-login-password --region "${AWS_DEFAULT_REGION}" \
  | docker login --username AWS --password-stdin "${ECR_REPO%%/*}"

# --platform : indispensable sur Mac Apple Silicon (les nœuds du cluster sont en amd64)
docker build --platform linux/amd64 -t "${ECR_REPO}:${IMAGE_TAG}" app/
docker push "${ECR_REPO}:${IMAGE_TAG}"
echo "Image publiée : ${ECR_REPO}:${IMAGE_TAG}"
```

**`scripts/50-deploy-app.sh`**

```bash
#!/usr/bin/env bash
# Phase 5b — Déploiement de l'application et de la sonde de disponibilité.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${IMAGE_TAG:?lancez avant : source ./env.sh}"

export ECR_REPO="$(terraform -chdir=terraform output -raw ecr_repository_url)"
kubectl apply -f k8s/00-namespace.yaml -f k8s/10-rbac.yaml
envsubst '${ECR_REPO} ${IMAGE_TAG}' < k8s/20-deployment.yaml | kubectl apply -f -
kubectl apply -f k8s/30-service.yaml -f k8s/40-pdb.yaml -f k8s/50-podmonitor.yaml \
              -f k8s/60-prober.yaml -f k8s/80-inflate.yaml -f k8s/90-load.yaml

echo "Attente des pods (Karpenter crée les nœuds Spot : ~1 à 2 min)…"
kubectl -n demo rollout status deploy/spot-demo --timeout=10m
kubectl -n demo get pods -o wide
kubectl get nodes -L karpenter.sh/nodepool,karpenter.sh/capacity-type,node.kubernetes.io/instance-type,topology.kubernetes.io/zone
```


```bash
./scripts/40-build-push-image.sh
./scripts/50-deploy-app.sh
```
Ce qu'on observe (c'est le **test T1**, voir phase 6) :
1. Les 6 pods passent en `Pending` : aucun nœud ne porte le label `workload=apps`.
2. Karpenter calcule qu'il faut **2 nœuds `.large`** et choisit des pools Spot avec *price-capacity-optimized*.
3. Les nœuds sont `Ready` en environ 1 minute.
4. Les pods passent en `Running`, à raison de 3 par nœud.

```bash
kubectl get nodeclaims -o wide          # TYPE, CAPACITY (spot), ZONE, NODE, READY
kubectl -n demo get pods -o wide
kubectl -n demo port-forward svc/spot-demo 8080:80   # laisser tourner ; http://localhost:8080 : badge vert « SPOT »
curl -s localhost:8080/                               # (2ᵉ terminal) pod=… node=… capacity=spot type=c6i.large zone=us-east-1b nodepool=spot
eks-node-viewer --resources cpu,memory --extra-labels karpenter.sh/capacity-type,node.kubernetes.io/instance-type,topology.kubernetes.io/zone
```
📸 Page web de l'app, `kubectl get nodeclaims -o wide`, eks-node-viewer (il affiche le **prix horaire** de chaque nœud), console EC2 avec la colonne *Cycle de vie de l'instance* = `spot`.

> Option : pour exposer l'app sur Internet le temps d'une capture, lancez `kubectl -n demo expose deploy/spot-demo --name spot-demo-public --type LoadBalancer --port 80 --target-port 8080`. Cette commande crée un Load Balancer **facturé à l'heure** : supprimez-le juste après (`kubectl -n demo delete svc spot-demo-public`). En production, on utiliserait l'AWS Load Balancer Controller.

### Phase 6 — Tests de tolérance aux interruptions (cœur de la démonstration)

**Poste d'observation** (idéal pour la vidéo) : 4 volets tmux.
```bash
tmux new-session -s demo \; split-window -h \; split-window -v \; select-pane -t 0 \; split-window -v
# volet 1 : nœuds en direct
kubectl get nodes -L karpenter.sh/capacity-type,karpenter.sh/nodepool,node.kubernetes.io/instance-type,topology.kubernetes.io/zone -w
# volet 2 : la sonde (2 requêtes/s) — chaque ligne : heure, OK/ERREUR, pod, nœud, capacité
kubectl -n demo logs -f prober
# volet 3 : décisions de Karpenter
kubectl -n kube-system logs -f deploy/karpenter -c controller | grep --line-buffered -iE 'interrupt|nodeclaim|disrupt|taint'
# volet 4 : vue graphique avec prix
eks-node-viewer --resources cpu,memory --extra-labels karpenter.sh/capacity-type,node.kubernetes.io/instance-type
```
Gardez aussi Grafana ouvert sur le tableau « ENSAH — Kubernetes sur EC2 Spot ».

Commandes utiles pendant les tests :
```bash
kubectl get nodeclaims -o wide
kubectl get events -A --field-selector involvedObject.kind=Node --sort-by=.lastTimestamp | tail -20   # SpotInterrupted, …
kubectl get nodepool spot -o jsonpath='{.status.resources}'; echo                                    # vCPU utilisés par le NodePool
# Horodatages de création et de disponibilité des NodeClaims (latence de provisionnement)
kubectl get nodeclaims -o jsonpath='{range .items[*]}{.metadata.name}{"  créé="}{.metadata.creationTimestamp}{"  ready="}{.status.conditions[?(@.type=="Ready")].lastTransitionTime}{"\n"}{end}'
```

**`scripts/simulate-spot-interruption.sh`**

```bash
#!/usr/bin/env bash
# Test T2 — Simule l'avis d'interruption Spot d'un nœud Karpenter, SANS AWS FIS.
# On dépose dans la file SQS de Karpenter le message exact qu'EventBridge y dépose lors d'une
# vraie interruption ("EC2 Spot Instance Interruption Warning"). Karpenter réagit comme en réel :
# cordon + drain du nœud, nouveau nœud lancé en parallèle, puis terminaison de l'instance.
# Usage : ./scripts/simulate-spot-interruption.sh [NOM_DU_NOEUD]
set -euo pipefail
: "${CLUSTER_NAME:?lancez avant : source ./env.sh}"

NODE="${1:-$(kubectl get nodes -l karpenter.sh/capacity-type=spot -o jsonpath='{.items[0].metadata.name}')}"
[ -n "${NODE}" ] || { echo "Aucun nœud Spot Karpenter trouvé."; exit 1; }
INSTANCE_ID="$(kubectl get node "${NODE}" -o jsonpath='{.spec.providerID}' | awk -F/ '{print $NF}')"
QUEUE_URL="$(aws sqs get-queue-url --queue-name "${CLUSTER_NAME}" --query QueueUrl --output text)"
NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

BODY=$(cat <<EOF
{"version":"0","id":"simulation-$(date +%s)","detail-type":"EC2 Spot Instance Interruption Warning","source":"aws.ec2","account":"${AWS_ACCOUNT_ID}","time":"${NOW}","region":"${AWS_DEFAULT_REGION}","resources":["arn:aws:ec2:${AWS_DEFAULT_REGION}:${AWS_ACCOUNT_ID}:instance/${INSTANCE_ID}"],"detail":{"instance-id":"${INSTANCE_ID}","instance-action":"terminate"}}
EOF
)

echo "$(date -u +%H:%M:%S) UTC — interruption simulée du nœud ${NODE} (instance ${INSTANCE_ID})"
aws sqs send-message --queue-url "${QUEUE_URL}" --message-body "${BODY}" --query MessageId --output text
echo "Observez : kubectl get nodes -w  |  kubectl -n demo logs -f prober  |  journaux Karpenter"
```

**`scripts/availability-report.sh`**

```bash
#!/usr/bin/env bash
# Disponibilité mesurée par la sonde (pod "prober") sur une fenêtre de temps.
# Usage : ./scripts/availability-report.sh [durée]   ex. 10m, 30m, 1h  (défaut : 15m)
set -euo pipefail
cd "$(dirname "$0")/.."
SINCE="${1:-15m}"
mkdir -p results
LOG="results/prober-$(date +%Y%m%d-%H%M%S).log"
kubectl -n demo logs prober --since="${SINCE}" > "${LOG}"

OK=$(grep -c ' OK ' "${LOG}" || true)
KO=$(grep -c ' ERREUR' "${LOG}" || true)
TOTAL=$((OK + KO))
[ "${TOTAL}" -gt 0 ] || { echo "Aucune mesure dans ${LOG}"; exit 1; }

awk -v ok="${OK}" -v ko="${KO}" -v t="${TOTAL}" \
  'BEGIN { printf "Requêtes : %d | succès : %d | échecs : %d | disponibilité : %.2f %%\n", t, ok, ko, 100 * ok / t }'
if [ "${KO}" -gt 0 ]; then
  echo "Première erreur : $(grep ' ERREUR' "${LOG}" | head -1 | cut -d' ' -f1) UTC — dernière : $(grep ' ERREUR' "${LOG}" | tail -1 | cut -d' ' -f1) UTC"
fi
echo "Réponses par type de capacité :"
{ grep ' OK ' "${LOG}" | grep -o 'capacity=[a-z-]*' | sort | uniq -c; } || true
echo "Réponses par nœud :"
{ grep ' OK ' "${LOG}" | grep -o 'node=[^ ]*' | sort | uniq -c; } || true
echo "Journal brut : ${LOG}"
```


Les scripts `fis-interrupt.sh` et `terminate-node.sh` sont en **annexe D**.

#### T1 — Provisionnement Spot automatique *(déjà réalisé en phase 5)*
- **But** : montrer que Karpenter crée des nœuds **Spot** adaptés aux pods, sans groupe de nœuds prédéfini.
- **Mesures** :
  - délai entre `Pending` et `Running` (horodatages des NodeClaims ci-dessus) ;
  - types, zones et prix des nœuds (eks-node-viewer).
- **Attendu** : 2 nœuds `.large` Spot, éventuellement de types ou de zones différents, avec 3 pods chacun. Délai de l'ordre d'une minute.

#### T2 — Interruption Spot simulée (file SQS, gratuit, rejouable)
- **Principe** : on dépose dans la file SQS de Karpenter **le même message** qu'EventBridge y dépose lors d'une vraie interruption (`EC2 Spot Instance Interruption Warning`, version `0`, source `aws.ec2`). Karpenter suit donc exactement son chemin réel. Seule différence : c'est Karpenter, et non EC2, qui termine l'instance après le drain.
- **Protocole** :
  1. Vérifiez l'état initial : 2 nœuds Spot, 6 pods `Running`, la sonde n'affiche que des `OK`.
  2. Lancez `./scripts/simulate-spot-interruption.sh` et notez **t0**.
  3. Observez puis notez les heures suivantes (les volets tmux affichent des heures en UTC) :

     | Repère | Événement observé |
     |---|---|
     | t1 | Le nœud passe en `SchedulingDisabled` |
     | t2 | Le nouveau nœud est `Ready` |
     | t3 | Les 6 pods sont `Running` |
     | t4 | L'ancien nœud a disparu |

  4. Lancez `./scripts/availability-report.sh 10m`.
- **Attendu avec les quotas par défaut** :
  - Le NodePool `spot` est déjà à sa limite de 4 vCPU. De plus, le quota Spot de 5 vCPU n'autorise pas un 3ᵉ nœud Spot tant que l'ancien tourne. Karpenter lance donc le remplaçant dans le **NodePool `on-demand`** : c'est le **repli automatique**.
  - Les pods sont évincés **un par un** (PDB) et la sonde reste à **100 %**.
  - Dans les minutes suivantes, la **consolidation** peut remplacer ce nœud On-Demand par un nœud **Spot** moins cher dès que la limite le permet. C'est le **retour au Spot**, à capturer.
- **Attendu avec des quotas augmentés** : le remplaçant est directement **Spot**, dans un autre pool (Karpenter a marqué le pool interrompu comme indisponible).
- **Preuves** :
  - ligne `initiating delete from interruption message` dans les journaux Karpenter ;
  - événement `SpotInterrupted` sur le nœud ;
  - courbe « Messages d'interruption reçus » (`spot_interrupted`) dans Grafana ;
  - rapport de disponibilité.

#### T3 — Interruption Spot **réelle** avec AWS FIS (Paid plan)
- **Principe** : AWS FIS demande à EC2 d'interrompre **une** instance Spot portant le tag `karpenter.sh/nodepool=spot`. EC2 envoie une **recommandation de rééquilibrage**, puis l'**avis d'interruption**, et reprend l'instance **2 minutes** plus tard.
- **Lancement** : `./scripts/fis-interrupt.sh`. Autre possibilité : console EC2 → *Spot Requests* → sélectionner → *Actions* → *Initiate interruption*.
- **Attendu** :
  - Karpenter publie un événement pour la recommandation de rééquilibrage, sans agir.
  - Sur l'avis d'interruption, il réagit comme en T2.
  - L'instance passe à l'état `terminated`. C'est Karpenter qui la termine après le drain, ou EC2 au plus tard 2 minutes après l'avis.
  - Disponibilité de 100 % si le nouveau nœud est prêt avant la reprise.
- **Coût** : 0,10 $ par minute d'action FIS, soit environ 0,20 $ par expérience.
- **Comparaison T2 / T3** : délais, types de messages reçus (courbe Grafana), comportement final de l'instance.

#### T4 — Perte brutale d'un nœud, sans préavis (point de comparaison)
- **Lancement** : `./scripts/terminate-node.sh` termine directement l'instance EC2.
- **Attendu** :
  - Karpenter reçoit l'événement de changement d'état (message `instance_terminated`) et remplace le nœud.
  - Mais les 3 pods du nœud **meurent instantanément**. Quelques requêtes peuvent échouer, le temps que le Service retire les pods morts.
  - Sans cette gestion d'événements, Kubernetes attendrait que le nœud soit déclaré `NotReady`, puis la tolérance par défaut de **300 s** avant de recréer les pods ailleurs.
- **Conclusion à tirer** : **le préavis de 2 minutes, exploité par Karpenter, fait la différence**. Comparez la disponibilité de T4 à celle de T2 et T3.

#### T5 — Limite Spot atteinte : repli On-Demand puis consolidation
1. État initial : 2 nœuds Spot pleins, NodePool `spot` à 4 vCPU sur 4.
2. `kubectl -n demo scale deploy/inflate --replicas=1`. Un pod qui demande 1 vCPU ne tient sur aucun nœud existant, donc Karpenter crée un nœud dans le NodePool **`on-demand`** (`CAPACITY=on-demand` dans `kubectl get nodeclaims -o wide`).
3. `kubectl -n demo scale deploy/inflate --replicas=0`. Le nœud On-Demand devient vide et Karpenter le **supprime** après `consolidateAfter` (1 min).
4. En théorie, et à expliquer dans le rapport : si EC2 répond *capacité Spot insuffisante* (`InsufficientInstanceCapacity`) ou *quota dépassé* (`MaxSpotInstanceCountExceeded`), Karpenter met cette offre en cache comme indisponible pendant 3 minutes et se replie de la même façon.

#### T6 *(optionnel)* — Montée en charge : HPA + Karpenter
```bash
kubectl apply -f k8s/70-hpa.yaml
kubectl -n demo scale deploy/load --replicas=4        # 4 boucles qui appellent /burn?ms=150
kubectl -n demo get hpa spot-demo -w                  # l'utilisation CPU dépasse 60 %, le nombre de réplicas monte jusqu'à 12
```
- **Attendu** : de nouveaux pods passent en `Pending`. Karpenter ajoute un nœud de repli On-Demand. Avec les quotas par défaut, quelques pods restent `Pending` : les **limites des NodePools** jouent leur rôle de **garde-fou de coût**, ce qui est à expliquer.
- **Arrêt** : `kubectl -n demo scale deploy/load --replicas=0`. Après la fenêtre de stabilisation du HPA (environ 5 min), le nombre de réplicas redescend et la consolidation supprime les nœuds inutiles. Remettez ensuite l'état initial :
  ```bash
  kubectl delete -f k8s/70-hpa.yaml && kubectl -n demo scale deploy/spot-demo --replicas=6
  ```

### Phase 7 — Analyse des coûts

**7.1 Modèle de coût**

C_total = C_EKS + C_nœud système + Σ C_nœuds Spot + C_repli On-Demand + C_IPv4 publiques + C_EBS (+ C_Load Balancer + C_FIS + C_transfert de données)

| Poste (us-east-1, fin novembre 2026) | Hypothèse | $/heure |
|---|---|---|
| Plan de contrôle EKS | *standard support*, fixe | 0,100 |
| Nœud système | t3.large On-Demand à 0,0832 $/h | 0,083 |
| 2 nœuds applicatifs Spot | environ 0,035 $/h chacun (c6i, m6i ou t3 `.large`, prix relevés publiquement fin novembre 2026) | ≈ 0,070 |
| Adresses IPv4 publiques | 3 × 0,005 $ | 0,015 |
| Disques EBS gp3 | 30 + 2 × 20 Go ≈ 70 Go à 0,08 $/Go-mois | ≈ 0,008 |
| **Total** | | **≈ 0,28 $/h** |
| *Même cluster, nœuds applicatifs en On-Demand* | 2 × 0,085 à 0,096 $/h | ≈ 0,38 à 0,40 $/h |

> Remarque à faire au jury : sur un petit cluster, les **coûts fixes** (plan de contrôle EKS, nœud système) pèsent lourd. L'économie Spot porte sur les **nœuds applicatifs** : environ 60 %. Elle devient décisive quand le nombre de nœuds augmente (voir la projection).

**7.2 Prix Spot et On-Demand mesurés : script Python**

**`scripts/cost_analysis.py`**

```python
#!/usr/bin/env python3
"""cost_analysis.py — Analyse des coûts Spot vs On-Demand (projet ENSAH, Kubernetes sur EC2 Spot).

1) Récupère le prix Spot actuel de chaque type d'instance dans chaque zone (API EC2)
   et le prix On-Demand (API AWS Price List).
2) Calcule l'économie Spot (%) par type et le coût mensuel d'un nœud (730 h).
3) Projette le coût mensuel d'un cluster de N nœuds : 100 % On-Demand, 100 % Spot, mixte.

Sorties : tableau dans le terminal + results/prices.csv, results/projection.csv,
          results/spot_vs_ondemand.png (si matplotlib est installé)

Exemple :
  pip install boto3 matplotlib
  python3 scripts/cost_analysis.py --region us-east-1 --nodes 10 --od-share 0.3
"""
import argparse
import csv
import json
import os
import statistics
import sys
from datetime import datetime, timezone

HOURS_PER_MONTH = 730
EKS_CONTROL_PLANE_USD_H = 0.10  # cluster EKS en "standard support"
DEFAULT_TYPES = ("c5.large,c6i.large,c6a.large,c7i.large,m5.large,m6i.large,"
                 "m6a.large,m7i.large,r5.large,r6i.large")


def spot_prices(ec2, types):
    """Dernier prix Spot connu par (type, zone). StartTime=maintenant renvoie le prix en vigueur."""
    latest = {}
    paginator = ec2.get_paginator("describe_spot_price_history")
    for page in paginator.paginate(InstanceTypes=types, ProductDescriptions=["Linux/UNIX"],
                                   StartTime=datetime.now(timezone.utc)):
        for item in page["SpotPriceHistory"]:
            key = (item["InstanceType"], item["AvailabilityZone"])
            if key not in latest or item["Timestamp"] > latest[key][1]:
                latest[key] = (float(item["SpotPrice"]), item["Timestamp"])
    by_type = {}
    for (itype, zone), (price, _ts) in latest.items():
        by_type.setdefault(itype, {})[zone] = price
    return by_type


def parse_on_demand(price_list):
    """Extrait le prix horaire USD d'une réponse Price List (liste de documents JSON)."""
    for raw in price_list:
        product = json.loads(raw) if isinstance(raw, str) else raw
        for term in product.get("terms", {}).get("OnDemand", {}).values():
            for dim in term.get("priceDimensions", {}).values():
                usd = float(dim.get("pricePerUnit", {}).get("USD", "0") or 0)
                if usd > 0:
                    return usd
    return None


def on_demand_price(pricing, region, itype):
    filters = [{"Type": "TERM_MATCH", "Field": field, "Value": value} for field, value in (
        ("instanceType", itype), ("regionCode", region), ("operatingSystem", "Linux"),
        ("tenancy", "Shared"), ("preInstalledSw", "NA"), ("capacitystatus", "Used"))]
    resp = pricing.get_products(ServiceCode="AmazonEC2", Filters=filters, MaxResults=10)
    return parse_on_demand(resp.get("PriceList", []))


def parse_overrides(text):
    """'t3.large=0.0832,m6i.large=0.096' -> {'t3.large': 0.0832, 'm6i.large': 0.096}"""
    prices = {}
    for item in filter(None, (s.strip() for s in (text or "").split(","))):
        name, value = item.split("=", 1)
        prices[name.strip()] = float(value)
    return prices


def build_rows(types, spot, on_demand):
    rows = []
    for itype in types:
        zones = spot.get(itype, {})
        s_min = min(zones.values()) if zones else None
        s_avg = statistics.mean(zones.values()) if zones else None
        od = on_demand.get(itype)
        rows.append({
            "instance_type": itype,
            "on_demand_usd_h": od,
            "spot_min_usd_h": s_min,
            "spot_avg_usd_h": round(s_avg, 5) if s_avg is not None else None,
            "saving_avg_pct": round((1 - s_avg / od) * 100, 1) if od and s_avg is not None else None,
            "zones": len(zones),
            "cheapest_zone": min(zones, key=zones.get) if zones else "",
            "on_demand_month_usd": round(od * HOURS_PER_MONTH, 2) if od else None,
            "spot_month_usd": round(s_avg * HOURS_PER_MONTH, 2) if s_avg is not None else None,
        })
    return rows


def projection(rows, nodes, od_share):
    """Cluster de `nodes` nœuds applicatifs, prix moyen d'un panier diversifié de types."""
    valid = [r for r in rows if r["on_demand_usd_h"] and r["spot_avg_usd_h"] is not None]
    if not valid:
        return []
    od_h = statistics.mean(r["on_demand_usd_h"] for r in valid)
    spot_h = statistics.mean(r["spot_avg_usd_h"] for r in valid)
    n_od = round(nodes * od_share)
    scenarios = [
        ("100 % On-Demand", nodes * od_h),
        ("100 % Spot", nodes * spot_h),
        (f"Mixte : {n_od} On-Demand + {nodes - n_od} Spot", n_od * od_h + (nodes - n_od) * spot_h),
    ]
    base = scenarios[0][1]
    return [{
        "scenario": name,
        "nodes_usd_h": round(nodes_h, 4),
        "cluster_usd_month": round((nodes_h + EKS_CONTROL_PLANE_USD_H) * HOURS_PER_MONTH, 2),
        "saving_on_nodes_pct": round((1 - nodes_h / base) * 100, 1),
    } for name, nodes_h in scenarios]


def fmt(value, pattern="{:.4f}"):
    return "n/d" if value is None else pattern.format(value)


def print_tables(rows, proj, region):
    print(f"\nPrix Linux en {region} au {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC (USD/heure)")
    print(f"{'Type':<12}{'On-Demand':>11}{'Spot min':>10}{'Spot moy':>10}{'Économie':>10}{'Zones':>7}  Zone la moins chère")
    for r in rows:
        print(f"{r['instance_type']:<12}{fmt(r['on_demand_usd_h']):>11}{fmt(r['spot_min_usd_h']):>10}"
              f"{fmt(r['spot_avg_usd_h']):>10}{fmt(r['saving_avg_pct'], '{:.1f} %'):>10}{r['zones']:>7}  {r['cheapest_zone']}")
    if proj:
        print(f"\nProjection mensuelle ({HOURS_PER_MONTH} h), plan de contrôle EKS inclus ({EKS_CONTROL_PLANE_USD_H} $/h)")
        for p in proj:
            print(f"  {p['scenario']:<38} {p['cluster_usd_month']:>9.2f} $/mois   "
                  f"(économie sur les nœuds : {p['saving_on_nodes_pct']:.1f} %)")


def write_csv(path, rows):
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_chart(path, rows, region):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib absent : graphique non généré (pip install matplotlib)")
        return
    data = [r for r in rows if r["on_demand_usd_h"] and r["spot_avg_usd_h"] is not None]
    if not data:
        return
    x = range(len(data))
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.bar([i - 0.2 for i in x], [r["on_demand_usd_h"] for r in data], width=0.4, label="On-Demand")
    ax.bar([i + 0.2 for i in x], [r["spot_avg_usd_h"] for r in data], width=0.4, label="Spot (moyenne des zones)")
    for i, r in zip(x, data):
        ax.text(i + 0.2, r["spot_avg_usd_h"], f"-{r['saving_avg_pct']:.0f}%", ha="center", va="bottom", fontsize=8)
    ax.set_xticks(list(x))
    ax.set_xticklabels([r["instance_type"] for r in data], rotation=30, ha="right")
    ax.set_ylabel("USD / heure")
    ax.set_title(f"Prix Spot vs On-Demand — {region} — {datetime.now(timezone.utc):%Y-%m-%d}")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    print(f"Graphique : {path}")


def main():
    ap = argparse.ArgumentParser(description="Analyse des coûts Spot vs On-Demand")
    ap.add_argument("--region", default=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"))
    ap.add_argument("--types", default=DEFAULT_TYPES, help="types d'instances séparés par des virgules")
    ap.add_argument("--nodes", type=int, default=10, help="taille du cluster pour la projection")
    ap.add_argument("--od-share", type=float, default=0.3, help="part On-Demand du scénario mixte (0-1)")
    ap.add_argument("--od-prices", default="", help="prix On-Demand manuels si l'API Price List est refusée")
    ap.add_argument("--out", default="results", help="dossier de sortie")
    args = ap.parse_args()

    import boto3  # importé ici pour que --help fonctionne sans boto3

    types = [t.strip() for t in args.types.split(",") if t.strip()]
    spot = spot_prices(boto3.client("ec2", region_name=args.region), types)
    on_demand = parse_overrides(args.od_prices)
    missing = [t for t in types if t not in on_demand]
    if missing:
        pricing = boto3.client("pricing", region_name="us-east-1")  # point d'accès de l'API Price List
        for itype in missing:
            try:
                on_demand[itype] = on_demand_price(pricing, args.region, itype)
            except Exception as exc:  # ex. AccessDenied sur certains comptes
                print(f"[!] prix On-Demand indisponible pour {itype} ({exc}).\n"
                      f"    Relancez avec --od-prices type=prix,... (prix lus sur la page EC2 On-Demand Pricing)",
                      file=sys.stderr)
                if "AccessDenied" in str(exc):
                    break

    rows = build_rows(types, spot, on_demand)
    proj = projection(rows, args.nodes, args.od_share)
    print_tables(rows, proj, args.region)
    os.makedirs(args.out, exist_ok=True)
    write_csv(os.path.join(args.out, "prices.csv"), rows)
    write_csv(os.path.join(args.out, "projection.csv"), proj)
    write_chart(os.path.join(args.out, "spot_vs_ondemand.png"), rows, args.region)


if __name__ == "__main__":
    main()
```


```bash
pip install boto3 matplotlib
python3 scripts/cost_analysis.py --region us-east-1 --nodes 10 --od-share 0.3
# Les sorties vont dans results/ : prices.csv, projection.csv, spot_vs_ondemand.png
```
Le script interroge `DescribeSpotPriceHistory` (prix en vigueur dans chaque zone) et l'API **AWS Price List** (prix On-Demand). Il calcule l'économie par type et projette le coût mensuel de 10 nœuds :
- 100 % On-Demand,
- 100 % Spot,
- mixte (30 % On-Demand pour une base garantie, 70 % Spot).

Si l'API Price List est refusée, il suffit de passer les prix On-Demand à la main avec `--od-prices c6i.large=0.085,m6i.large=0.096,...`.

**7.3 Coût du cluster en direct**
- **Grafana**, tableau ENSAH : *Coût nœuds Karpenter ($/h)*, *Même capacité en On-Demand ($/h)* et *Économie réalisée (%)*. Ces indicateurs sont calculés à partir de la métrique Karpenter `karpenter_cloudprovider_instance_type_offering_price_estimate` et des labels des nœuds.
- **eks-node-viewer** : prix horaire par nœud et total mensuel projeté.

**7.4 Coût réellement facturé**
- **Billing → Cost allocation tags** : activez le tag `project`. Il est posé par eksctl, Karpenter et Terraform, mais n'apparaît qu'environ 24 h après activation.
- **Cost Explorer** : groupez par *Purchase option* (Spot ou On Demand) et par *Service*, puis filtrez sur le tag `project = ensah-spot-k8s`. Les données arrivent avec environ 24 h de retard : faites cette capture **en fin de projet**.

**7.5 Risque d'interruption** (à mettre en regard de l'économie)
- **Spot Instance Advisor** (https://aws.amazon.com/ec2/spot/instance-advisor/) : fréquence d'interruption historique par type (< 5 %, 5-10 %, …).
- **Score de placement Spot** (1 à 10, probabilité d'obtenir la capacité) :
  ```bash
  aws ec2 get-spot-placement-scores --region us-east-1 --region-names us-east-1 --single-availability-zone \
    --target-capacity 2 --instance-types c5.large c6i.large c6a.large m5.large m6i.large m6a.large r6i.large
  ```

**7.6 Éléments de discussion pour le rapport**
- **Ce que le Spot ne réduit pas** : le plan de contrôle EKS, l'EBS, les IPv4 publiques, le transfert de données, une éventuelle NAT Gateway (évitée ici).
- **Coût de la résilience** : nœud système On-Demand, réplicas supplémentaires et capacité de repli. Ce petit surcoût achète la disponibilité.
- **Combinaison en production** : *Savings Plans* ou instances réservées pour la base stable, **Spot** pour le reste et les pics, On-Demand en repli.
- **Quand ne pas utiliser le Spot** : bases de données avec un seul réplica, traitements longs non reprenables, contrôleurs critiques, applications qui supportent mal un arrêt en moins de 2 minutes.

📸 `results/spot_vs_ondemand.png`, tableau de projection, indicateurs de coût Grafana, eks-node-viewer, Cost Explorer.

### Phase 8 — Intégration continue GitHub Actions

**`.github/workflows/ci.yaml`**

```yaml
# Intégration continue : vérifie le code à chaque push / pull request (aucun accès AWS nécessaire)
name: ci

on:
  push:
  pull_request:

jobs:
  verifier:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6

      - name: Python — syntaxe de l'application et des scripts
        run: python3 -m py_compile app/app.py scripts/cost_analysis.py monitoring/gen_dashboard.py

      - name: Shell — syntaxe des scripts
        run: for f in scripts/*.sh env.sh; do bash -n "$f"; done

      - uses: hashicorp/setup-terraform@v4

      - name: Terraform — format et validation
        run: |
          terraform -chdir=terraform fmt -check -recursive
          terraform -chdir=terraform init -backend=false -input=false
          terraform -chdir=terraform validate

      - name: Kubernetes — validation des manifestes (kubeconform)
        run: |
          curl -sSL https://github.com/yannh/kubeconform/releases/latest/download/kubeconform-linux-amd64.tar.gz | tar xz kubeconform
          ./kubeconform -strict -summary -ignore-missing-schemas k8s/*.yaml

      - name: Docker — construction de l'image
        run: docker build --platform linux/amd64 -t spot-demo:ci app/
```


À chaque *push*, la CI vérifie la syntaxe Python et Shell, le format et la validité Terraform, la conformité des manifestes Kubernetes (kubeconform) et la construction de l'image Docker. Elle n'a **aucun accès AWS** : rien ne peut être créé ni facturé par erreur.
📸 Onglet *Actions* du dépôt avec un run vert.

### Phase 9 — Nettoyage complet (à la fin de **chaque** séance)

**`scripts/99-cleanup.sh`**

```bash
#!/usr/bin/env bash
# Phase 9 — Suppression du cluster et de tout ce qui coûte.
#   ./scripts/99-cleanup.sh         -> supprime le cluster (garde ECR + budget pour la séance suivante)
#   ./scripts/99-cleanup.sh --all   -> supprime AUSSI les ressources Terraform (fin de projet)
set -uo pipefail
cd "$(dirname "$0")/.."
: "${CLUSTER_NAME:?lancez avant : source ./env.sh}"

echo "1) Application (et un éventuel Service LoadBalancer)"
kubectl delete namespace demo --ignore-not-found --wait=true

echo "2) NodePools : Karpenter draine puis termine ses nœuds"
kubectl delete nodepools --all --ignore-not-found
kubectl wait --for=delete nodeclaims --all --timeout=10m 2>/dev/null || true
kubectl delete ec2nodeclasses --all --ignore-not-found   # Karpenter supprime aussi son instance profile
kubectl wait --for=delete ec2nodeclasses --all --timeout=5m 2>/dev/null || true

echo "3) Désinstallation de Karpenter et de la supervision"
helm uninstall karpenter -n "${KARPENTER_NAMESPACE}" || true
helm uninstall kps -n monitoring || true

echo "4) Pile CloudFormation Karpenter (rôles IAM, file SQS, règles EventBridge)"
aws cloudformation delete-stack --stack-name "Karpenter-${CLUSTER_NAME}"
aws cloudformation wait stack-delete-complete --stack-name "Karpenter-${CLUSTER_NAME}" \
  || echo "!! Échec : vérifiez la pile Karpenter-${CLUSTER_NAME} dans la console CloudFormation"

echo "5) Launch templates créés par Karpenter"
for lt in $(aws ec2 describe-launch-templates \
              --filters "Name=tag:karpenter.k8s.aws/cluster,Values=${CLUSTER_NAME}" \
              --query 'LaunchTemplates[].LaunchTemplateName' --output text); do
  aws ec2 delete-launch-template --launch-template-name "${lt}" >/dev/null && echo "   supprimé : ${lt}"
done

echo "6) Cluster EKS, groupe de nœuds système et VPC (~10 min)"
eksctl delete cluster --name "${CLUSTER_NAME}" --region "${AWS_DEFAULT_REGION}" --wait

if [ "${1:-}" = "--all" ]; then
  echo "7) Ressources Terraform (ECR, budget, FIS)"
  terraform -chdir=terraform destroy -auto-approve
fi

echo "8) Contrôle final — les tableaux suivants doivent être VIDES"
aws ec2 describe-instances \
  --filters "Name=tag-key,Values=kubernetes.io/cluster/${CLUSTER_NAME}" \
            "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query 'Reservations[].Instances[].[InstanceId,InstanceType,State.Name]' --output table
aws ec2 describe-volumes --filters Name=status,Values=available \
  --query 'Volumes[].[VolumeId,Size,CreateTime]' --output table
aws elbv2 describe-load-balancers --query 'LoadBalancers[].LoadBalancerName' --output table
aws elb describe-load-balancers --query 'LoadBalancerDescriptions[].LoadBalancerName' --output table
aws eks list-clusters --query 'clusters' --output table
```


```bash
./scripts/99-cleanup.sh          # fin de séance : supprime le cluster, garde ECR et budget
./scripts/99-cleanup.sh --all    # fin de projet : supprime aussi les ressources Terraform
```
Ordre important :
1. Supprimer les **NodePools** **avant** de désinstaller Karpenter, sinon ses instances deviennent orphelines.
2. Supprimer l'**EC2NodeClass**, pour que Karpenter retire son *instance profile*. Sinon la suppression de la pile CloudFormation échoue.
3. Supprimer la pile CloudFormation.
4. Supprimer le cluster.

Contrôle visuel final dans la console :
- EC2 : aucune instance ni aucun volume *available* ;
- EKS : aucun cluster ;
- CloudFormation : aucune pile `eksctl-…` ni `Karpenter-…` ;
- Load Balancers : aucun.

📸 Capture de la console vide : c'est une preuve de rigueur à montrer en fin de vidéo.

---

## 6. Tableaux de résultats à remplir

Remplissez ces tableaux pendant les tests : ils iront tels quels au chapitre 4 du rapport. Les heures sont en UTC, telles que les affichent la sonde et Karpenter.

**6.1 — Provisionnement (T1)**

| NodeClaim | Type | Capacité | Zone | Prix ($/h) | Créé à | Ready à | Délai (s) |
|---|---|---|---|---|---|---|---|
| | | spot | | | | | |
| | | spot | | | | | |

**6.2 — Interruptions (T2, T3, T4)**

| Test | Nœud ciblé (type, zone) | t0 déclenchement | t1 cordon | t2 nouveau nœud Ready | t3 pods Running | t4 ancien nœud supprimé | Remplaçant (type, capacité) | Requêtes | Échecs | Disponibilité |
|---|---|---|---|---|---|---|---|---|---|---|
| T2 simulation SQS | | | | | | | | | | |
| T3 AWS FIS | | | | | | | | | | |
| T4 perte brutale | | | | | | | | | | |

**6.3 — Repli et consolidation (T5)**

| Étape | Heure | Nœuds Spot | Nœuds On-Demand (repli) | Coût nœuds Karpenter ($/h, Grafana) |
|---|---|---|---|---|
| État initial | | 2 | 0 | |
| inflate = 1 (repli) | | 2 | 1 | |
| inflate = 0 (consolidation) | | 2 | 0 | |

**6.4 — Coûts** : copiez `results/prices.csv` et `results/projection.csv` (sortie du script), et notez le coût réel de la session : durée × coût horaire Grafana, puis Cost Explorer en fin de projet.

---

## 7. Le rapport : plan détaillé et textes de départ

**Forme** : 25 à 35 pages hors annexes, police 11-12 pt, pages numérotées, figures et tableaux numérotés et légendés, sources citées. Les extraits de code restent courts dans le corps du rapport (10 à 15 lignes au maximum) ; le code complet va en annexe ou dans le dépôt GitHub (lien en page de garde).

### 7.1 Plan détaillé

| Partie | Pages | Contenu | Figures et tableaux |
|---|---|---|---|
| Page de garde | 1 | Université Abdelmalek Essaâdi — ENSAH, filière Ingénierie des Données, module, titre, binôme, encadrant Pr. H. ROUTAIB, 2026/2027, lien GitHub et lien de la vidéo | logos |
| Remerciements, résumé, abstract, abréviations, sommaires | 3-4 | Textes de départ ci-dessous | liste des figures et des tableaux |
| **Introduction générale** | 1,5-2 | Contexte, problématique, objectifs, démarche, plan | — |
| **Ch. 1 — Contexte et état de l'art** | 7-9 | 1.1 Conteneurs et Docker · 1.2 Kubernetes (plan de contrôle, nœuds, pods, Deployment, Service, scheduler) · 1.3 Amazon EKS · 1.4 Modèles de tarification EC2 (On-Demand, Savings Plans/réservées, Spot) · 1.5 Instances Spot : pools, prix, interruptions, rééquilibrage, stratégies d'allocation, quotas · 1.6 Approches Kubernetes + Spot et comparatif (§2.4) | architecture K8s, tableau des tarifications, tableau comparatif |
| **Ch. 2 — Analyse et conception** | 5-6 | 2.1 Besoins fonctionnels et non fonctionnels · 2.2 Architecture cible · 2.3 Stratégie de tolérance aux interruptions par couches (§2.5) · 2.4 Stratégie de maîtrise des coûts (limites, budget, nettoyage) · 2.5 Contraintes (type de compte, quotas) et dimensionnement (§3.2) · 2.6 Choix techniques justifiés (§3.1) | diagramme d'architecture, diagramme de séquence, tableaux des choix et du dimensionnement |
| **Ch. 3 — Réalisation** | 7-9 | 3.1 Environnement et versions · 3.2 IaC : Terraform et eksctl/CloudFormation · 3.3 Cluster EKS · 3.4 Karpenter (EC2NodeClass, NodePools) · 3.5 Application (code, Dockerfile, manifestes) · 3.6 Supervision (Prometheus, Grafana, tableau de bord) · 3.7 Dépôt GitHub et CI | captures console et terminal, extraits YAML commentés |
| **Ch. 4 — Tests, résultats et coûts** | 6-8 | 4.1 Protocole et outils de mesure (sonde, Grafana, journaux) · 4.2 Résultats T1 à T5 (tableaux §6) et analyse · 4.3 Analyse des coûts (§5 phase 7) · 4.4 Discussion : limites, risques, recommandations | chronologies, courbes Grafana, graphique Spot vs On-Demand, projection |
| **Conclusion et perspectives** | 1-1,5 | Bilan chiffré, apports, limites, perspectives | — |
| Webographie | 1 | Sources de la section 14 | — |
| Annexes | — | Fichiers principaux, commandes, journaux | — |

**Abréviations** : AMI, ASG, AZ, CI/CD, CNI, EBS, EC2, ECR, EKS, FIS, HPA, IaC, IAM, IMDS, MNG, NTH, OD, PDB, SCP, SQS, VPC.

### 7.2 Textes de départ (à personnaliser, puis remplacer les [crochets] par vos mesures)

**Résumé.** Ce projet, réalisé dans le cadre du module Cloud Computing, DataOps & MLOps, porte sur la configuration d'un cluster Kubernetes exécuté sur des instances Amazon EC2 Spot afin de réduire le coût d'hébergement d'applications conteneurisées. Nous avons déployé un cluster Amazon EKS avec eksctl. Ses nœuds applicatifs sont créés dynamiquement par Karpenter sur des instances Spot diversifiées, avec un repli automatique sur des instances On-Demand. La tolérance aux interruptions repose sur la réception des avis d'interruption via Amazon EventBridge et SQS, le drain anticipé des nœuds, un PodDisruptionBudget et l'arrêt gracieux de l'application. L'infrastructure complémentaire (registre ECR, budget d'alerte, expérience AWS FIS) est décrite avec Terraform. La supervision est assurée par Prometheus et Grafana, et le code est versionné sur GitHub avec une intégration continue. Lors des interruptions simulées et réelles, la disponibilité mesurée est de [X] %. L'économie atteint [Y] % sur les nœuds applicatifs par rapport à une configuration entièrement On-Demand.
*Mots-clés : Kubernetes, Amazon EKS, EC2 Spot, Karpenter, tolérance aux pannes, optimisation des coûts, Terraform, Prometheus.*

**Abstract.** This project, carried out for the Cloud Computing, DataOps & MLOps course, configures a Kubernetes cluster running on Amazon EC2 Spot Instances to reduce the cost of hosting containerized applications. An Amazon EKS cluster was created with eksctl. Its application nodes are provisioned on demand by Karpenter on diversified Spot capacity, with automatic fallback to On-Demand instances. Interruption tolerance relies on interruption notices delivered through Amazon EventBridge and SQS, proactive node draining, a PodDisruptionBudget and graceful application shutdown. Supporting infrastructure (ECR registry, budget alerts, AWS FIS experiment) is defined with Terraform, monitoring uses Prometheus and Grafana, and the code is versioned on GitHub with continuous integration. Simulated and real interruptions kept availability at [X] %, and the cost analysis shows [Y] % savings on application nodes compared with an all On-Demand setup.

**Introduction générale (trame).**
1. Le cloud a rendu l'infrastructure élastique, mais la facture devient un enjeu majeur : on parle de FinOps.
2. Kubernetes s'est imposé pour orchestrer les applications conteneurisées.
3. AWS vend sa capacité inutilisée sous forme d'instances Spot, jusqu'à 90 % moins chères, en échange du droit de les reprendre avec deux minutes de préavis.
4. **Problématique** : *comment exploiter des instances interruptibles pour héberger, de façon fiable, des applications conteneurisées sur Kubernetes, tout en réduisant significativement les coûts ?*
5. Objectifs : déployer un cluster opérationnel, faire tourner les applications sur Spot, mettre en place et **tester** des mécanismes de tolérance aux interruptions, **mesurer** l'économie.
6. Démarche : Infrastructure as Code, observabilité, tests de chaos.
7. Annonce du plan.

**Conclusion (trame).**
1. Rappel de la problématique.
2. Résultats chiffrés : disponibilité [X] % pendant les interruptions, remplacement d'un nœud en [Z] s, économie de [Y] % sur les nœuds.
3. Ce que le projet a apporté au binôme : EKS, Karpenter, IaC, chaos engineering, FinOps.
4. Limites :
   - quotas de compte,
   - application sans état,
   - sous-réseaux publics,
   - coûts fixes élevés pour un petit cluster.
5. Perspectives :
   - sous-réseaux privés et endpoints VPC,
   - instances Graviton (arm64, souvent moins chères),
   - consolidation *spot-to-spot*,
   - base garantie couverte par des Savings Plans,
   - GitOps (Argo CD),
   - charges avec état (volumes EBS et réplication),
   - EKS Auto Mode,
   - cluster entièrement décrit en Terraform.

### 7.3 Liste des captures à faire pendant le travail (cochez au fur et à mesure)

- [ ] `00-check-account.sh` : quotas et Spot autorisé
- [ ] `terraform apply` et budget dans la console
- [ ] Piles CloudFormation et vue d'ensemble du cluster EKS
- [ ] `kubectl get nodes` avant et après Karpenter
- [ ] `kubectl get nodepools,ec2nodeclasses`
- [ ] `kubectl get nodeclaims -o wide` (Spot)
- [ ] Console EC2, colonne *Cycle de vie de l'instance* = spot
- [ ] Page web de l'application (badge SPOT)
- [ ] Les 4 volets tmux pendant T2 et T3
- [ ] Journaux Karpenter avec `initiating delete from interruption message`
- [ ] Rapport de disponibilité
- [ ] Tableau de bord Grafana avant, pendant et après une interruption
- [ ] Tableau Karpenter Capacity
- [ ] eks-node-viewer avec les prix
- [ ] Graphique `spot_vs_ondemand.png` et projection
- [ ] Cost Explorer par *Purchase option*
- [ ] CI GitHub verte
- [ ] Console vide après nettoyage

---

## 8. La présentation : diapositive par diapositive

**Durée visée : 12 à 15 minutes**, plus les questions. Chaque membre présente environ la moitié. Une idée par diapositive, de grandes captures, des chiffres en gros, pas de murs de code (10 lignes au maximum). Code couleur constant : **vert = Spot**, **bleu = On-Demand**.

| # | Titre | Contenu | Visuel | Qui | Durée |
|---|---|---|---|---|---|
| 1 | Titre | Sujet, binôme, encadrant, ENSAH 2026/2027 | logos | Rida | 0:20 |
| 2 | Contexte et problématique | Coût du cloud, principe du Spot (jusqu'à −90 %), risque d'interruption (2 min), la question posée | schéma simple | Rida | 1:00 |
| 3 | Objectifs et livrables | 4 objectifs, outils imposés | icônes des outils | Amine | 0:40 |
| 4 | Le Spot en 1 diapositive | Pools (type × zone), préavis, rééquilibrage, stratégies d'allocation, quotas | schéma des pools | Rida | 1:10 |
| 5 | Architecture | Diagramme de la §3 commenté de bas en haut | diagramme | Rida | 1:20 |
| 6 | Pourquoi Karpenter ? | Comparatif MNG / NTH / Karpenter (§2.4), NodePools spot et repli | tableau réduit | Amine | 1:00 |
| 7 | Infrastructure as Code | Terraform (ECR, budget, FIS), eksctl + CloudFormation, scripts reproductibles | arborescence du dépôt | Rida | 0:50 |
| 8 | L'application et sa résilience | Docker → ECR, 6 réplicas, PDB, preStop, readiness, RBAC | extrait YAML (10 lignes) | Amine | 1:00 |
| 9 | Gestion d'une interruption | Diagramme de séquence | diagramme | Rida | 1:10 |
| 10 | Résultats des tests | Tableau T1 à T5 (délais, disponibilité), courbe Grafana pendant T2 | tableau + graphique | Amine | 1:30 |
| 11 | Analyse des coûts | Graphique Spot vs On-Demand, coût horaire réel, projection à 10 nœuds | graphique + 3 chiffres clés | Amine | 1:20 |
| 12 | Démonstration (option) | Extrait vidéo de 60 à 90 s de T2, en accéléré | vidéo | Amine | 1:30 |
| 13 | Difficultés et solutions | Free plan et SCP, quotas de 5 vCPU, sous-réseaux sans NAT, image arm64, alerte de budget et crédits | tableau à 2 colonnes | les deux | 0:50 |
| 14 | Conclusion et perspectives | Bilan chiffré, limites, 3 perspectives | — | Rida | 0:50 |
| 15 | Merci, questions | Liens GitHub et vidéo | QR codes | — | — |

Conseils :
- Répétez **deux fois** en vous chronométrant.
- Préparez les réponses de la section 12.
- Gardez une version PDF de secours.
- Ne lancez **pas** de création de cluster en direct : montrez la vidéo.

---

## 9. La vidéo d'implémentation : scénario minuté

**Objectif** : une vidéo de **8 à 10 minutes**, narrée en français par les deux membres, qui **prouve** que tout fonctionne. Le meilleur moment est l'interruption avec une sonde qui reste à 100 %.

**Préparation technique**
- Outil : **OBS Studio** (gratuit) en 1920×1080, 30 i/s, sortie MP4 (H.264). Utilisez un micro-casque et enregistrez dans une pièce calme.
- Terminal : police de 16 à 18 pt, fond sombre, invite courte (`export PS1='$ '`), tmux en 4 volets (phase 6).
- **Ne montrez jamais** de clés d'accès, de contenu `~/.aws/credentials` ni le mot de passe Grafana. Floutez-les au montage si besoin.
- Enregistrez **par séquences** et accélérez les attentes (création du cluster en ×10 ou ×20) avec un texte à l'écran « accéléré ×10 ».
- Montage : Shotcut, DaVinci Resolve ou Clipchamp. Ajoutez un titre et une diapositive de fin.
- Mise en ligne : YouTube « non répertoriée » ou Google Drive, avec le lien dans le rapport.

| Temps | Séquence | À l'écran | Narration (idée) |
|---|---|---|---|
| 0:00-0:30 | Introduction | Diapositive titre, puis architecture | Sujet, objectif, binôme |
| 0:30-1:15 | Le dépôt | GitHub : arborescence, CI verte | « Tout est décrit en code et reproductible » |
| 1:15-2:15 | Terraform et cluster | `terraform apply` puis `10-create-cluster.sh` (accéléré), `kubectl get nodes` | Rôle de Terraform, d'eksctl et de la pile CloudFormation Karpenter |
| 2:15-3:00 | Supervision et Karpenter | `20-…` et `30-…`, `kubectl get nodepools`, extrait de `nodepools.yaml` | NodePool spot prioritaire, repli On-Demand, limites |
| 3:00-4:15 | Application sur Spot (T1) | Build et push, déploiement, pods `Pending` puis nœuds Spot créés (eks-node-viewer), page web « SPOT » | Provisionnement en 1 minute, prix affichés |
| 4:15-6:30 | **Interruption (T2 ou T3)** | 4 volets tmux, puis `availability-report.sh` | Commenter chaque étape : avis, cordon, nouveau nœud, évictions, 0 erreur |
| 6:30-7:15 | Repli et retour (T5) | inflate 1 puis 0, NodeClaim `on-demand`, consolidation | Repli automatique et maîtrise des coûts |
| 7:15-8:15 | Coûts | Tableau Grafana (économie en %), sortie de `cost_analysis.py`, graphique | Chiffres clés |
| 8:15-9:00 | Nettoyage | `99-cleanup.sh` (accéléré), console vide | Rigueur, aucun coût résiduel |
| 9:00-9:30 | Conclusion | Diapositive de fin | Bilan et perspectives |

> Conseil : faites **une séance dédiée au tournage**. Créez le cluster, enregistrez les séquences 3:00 à 8:15 d'une traite, puis nettoyez. Gardez T2 (rejouable à volonté) comme valeur sûre et T3 (FIS) en bonus.

---

## 10. Organisation du binôme et planning

| Domaine | ADERKANE Rida | EL ABIDI Mohamed Amine |
|---|---|---|
| Compte, quotas, budget | ✔ responsable | relit |
| Terraform (ECR, budget, FIS) | ✔ | relit |
| eksctl, CloudFormation, Karpenter, NodePools | ✔ | relit |
| Application Python, Dockerfile, ECR, manifestes | relit | ✔ |
| Prometheus, Grafana, tableau de bord | relit | ✔ |
| CI GitHub Actions | relit | ✔ |
| Tests T1 à T5 (exécution et mesures) | ✔ T2, T3, T4 | ✔ T1, T5, T6 |
| Analyse des coûts (script, Cost Explorer) | relit | ✔ |
| Rapport | Ch. 1.3-1.6, Ch. 3.1-3.4, Ch. 4.1-4.2 | Ch. 1.1-1.2, Ch. 3.5-3.7, Ch. 4.3 |
| Rédigé ensemble | Introduction, Ch. 2, 4.4, conclusion | Introduction, Ch. 2, 4.4, conclusion |
| Présentation et vidéo | diapositives 1, 2, 4, 5, 7, 9, 14 ; narration infra et tests | diapositives 3, 6, 8, 10 à 12 ; narration app et coûts ; montage |

**Planning indicatif sur deux semaines** (à caler sur la date de remise) :

| Jour | Tâches | Séance AWS ? |
|---|---|---|
| J1 | Compte au Paid plan, MFA, IAM, outils, `00-check-account.sh`, **demande de quotas**, dépôt GitHub | non |
| J2 | Lecture de la section 2, schéma d'architecture, `terraform apply` | non (pas de cluster) |
| J3 | Phases 2 à 4 : cluster, supervision, Karpenter, vérifications, **nettoyage** | oui (~3 h) |
| J4 | App et Docker en local (`python3 app/app.py`), CI | non |
| J5 | Phases 2 à 5 et test T1, captures, nettoyage | oui |
| J6-J7 | Tests T2 à T5 (et T6), mesures, captures, script de coûts, nettoyage | oui (2 × 3 h) |
| J8-J10 | Rédaction du rapport (chacun ses chapitres) et relecture croisée | non |
| J11 | Diapositives et répétition | non |
| J12 | **Séance de tournage** de la vidéo, puis nettoyage | oui |
| J13 | Montage, finalisation du rapport, Cost Explorer (coûts réels) | non |
| J14 | Répétition finale, `99-cleanup.sh --all`, remise | non |

---

## 11. Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| `UnauthorizedOperation … explicit deny … service control policy` au lancement Spot ou `CreateFleet` | Compte au Free plan (SCP du Free Tier) | Passer au **Paid plan** (les crédits restent valables) et relancer `00-check-account.sh` |
| Journaux Karpenter : `MaxSpotInstanceCountExceeded` ou `VcpuLimitExceeded` | Quota Spot ou On-Demand atteint | Normal avec les quotas par défaut : Karpenter se replie. Sinon, baisser les limites ou demander une hausse de quota (§4.4) |
| Pods `Pending` et journaux `all available instance types exceed limits for nodepool` (ou message proche) | Limites `cpu` des NodePools atteintes | Garde-fou voulu. Augmenter `limits.cpu` si le quota le permet |
| Pods `Pending` et aucun NodeClaim créé | Mauvais `nodeSelector`, EC2NodeClass non prête, contraintes trop strictes | `kubectl describe pod`, `kubectl get ec2nodeclass default -o yaml` (conditions), journaux Karpenter |
| NodeClaim lancé mais nœud jamais `Ready` | Nœud dans un sous-réseau **privé** sans NAT | Vérifier `.status.subnets` de l'EC2NodeClass (publics uniquement) et `associatePublicIPAddress: true` |
| `ImagePullBackOff` et `exec format error` / `no match for platform` | Image construite en arm64 (Mac Apple Silicon) | Reconstruire avec `--platform linux/amd64`, puis pousser à nouveau |
| `ImagePullBackOff` : image introuvable ou accès refusé sur ECR | URL, étiquette ou région de l'image incorrecte | `terraform output ecr_repository_url`, `aws ecr list-images --repository-name spot-k8s-ensah/spot-demo` |
| `error: You must be logged in to the server (Unauthorized)` | Mauvaise identité IAM ou kubeconfig absent | `aws sts get-caller-identity`, `aws eks update-kubeconfig --name $CLUSTER_NAME`, *access entry* pour le binôme (§4.1) |
| `helm` : 403 en tirant `oci://public.ecr.aws/karpenter/karpenter` | Ancienne session Docker/Helm sur public.ecr.aws | `helm registry logout public.ecr.aws` (déjà dans le script) |
| eksctl : *AlreadyExistsException* (pile CloudFormation) | Restes d'une tentative précédente | Supprimer la pile dans CloudFormation, puis relancer |
| eksctl : zone sans capacité | Capacité ponctuelle | Relancer. eksctl évite déjà la zone `use1-az3` |
| Suppression de la pile `Karpenter-…` en échec | Instance profile encore attaché au rôle | `kubectl delete ec2nodeclasses --all` avant de désinstaller Karpenter. Sinon, supprimer l'instance profile dans IAM, puis la pile |
| Indicateurs de coût vides dans Grafana | Labels des nœuds non exportés, ou Karpenter non collecté | Prometheus → *Status → Targets* (cible `karpenter` UP) ; requête `kube_node_labels` (doit montrer `label_karpenter_sh_capacity_type`) |
| Aucune alerte de budget reçue | Budgets mis à jour plusieurs fois par jour seulement ; crédits inclus | Patienter. Vérifier que `include_credit = false` |
| `simulate-spot-interruption.sh` sans effet | Mauvaise file SQS ou Karpenter sans `interruptionQueue` | `aws sqs get-queue-url --queue-name $CLUSTER_NAME` ; vérifier les paramètres Helm de Karpenter |
| Le cluster ne se supprime pas (dépendances VPC) | Load Balancer ou nœuds encore présents | Supprimer les Services `LoadBalancer` et les NodePools, puis relancer `eksctl delete cluster` |

> **AWS Academy Learner Lab.** Si l'enseignant fournit un Learner Lab plutôt qu'un compte personnel : la création de rôles IAM y est restreinte (on utilise le `LabRole`). D'après la documentation du lab, la fonction **EC2 Fleet** n'y est pas prise en charge, donc Karpenter ne pourra pas fonctionner. Vérifiez la page « Service usage and other restrictions » du lab. Utilisez alors la **variante « groupe de nœuds géré Spot »** de l'annexe F, en choisissant le `LabRole` pour le cluster et les nœuds, si le Spot y est autorisé.

---

## 12. Questions probables à la soutenance

1. **Qu'est-ce qu'une instance Spot, et pourquoi est-elle moins chère ?** C'est de la capacité EC2 inutilisée, vendue avec une forte remise (jusqu'à 90 %). AWS peut la reprendre avec un préavis de 2 minutes.
2. **Que se passe-t-il exactement lors d'une interruption ?**
   - EC2 émet l'avis, transmis par EventBridge à SQS.
   - Karpenter le lit, marque le pool indisponible, rend le nœud non planifiable et lance un remplaçant.
   - Il vide le nœud en respectant le PDB.
   - Les pods s'arrêtent proprement (preStop, readiness à 503, SIGTERM).
   - EC2 reprend l'instance. Voir le diagramme de séquence.
3. **Recommandation de rééquilibrage et avis d'interruption : quelle différence ?**
   - La recommandation signale un **risque élevé**, parfois en avance.
   - L'avis annonce une reprise **certaine** dans 2 minutes.
   - Karpenter n'agit que sur l'avis. Sur la recommandation, il publie seulement un événement.
4. **Pourquoi Karpenter plutôt que Cluster Autoscaler avec des groupes Spot ?**
   - Pas de groupes figés : il choisit parmi des dizaines de types.
   - Il est plus rapide.
   - Il gère nativement les interruptions et se replie sur l'On-Demand.
   - La consolidation réduit les coûts.
5. **Comment l'application reste-t-elle disponible ?**
   - 6 réplicas répartis sur 2 nœuds au moins, avec un PDB.
   - Drain anticipé et remplacement en parallèle.
   - Arrêt gracieux.
   - Sondes readiness et liveness.
   - Disponibilité mesurée par la sonde : [X] %.
6. **À quoi servent le PodDisruptionBudget et le `preStop` ?**
   - Le **PDB** limite le nombre de pods évincés à la fois (1).
   - Le **`preStop`** laisse 5 secondes au Service pour retirer le pod avant le SIGTERM, ce qui évite les requêtes perdues.
7. **Pourquoi diversifier les types d'instances et les zones ?**
   - Chaque pool (type × zone) a sa propre capacité.
   - Plus il y a de pools, moins le risque d'interruption ou d'indisponibilité est élevé.
   - La stratégie `price-capacity-optimized` a ainsi plus de choix.
8. **Que se passe-t-il s'il n'y a plus de Spot du tout ?** Karpenter met l'offre en cache comme indisponible pendant 3 minutes et se replie sur le NodePool On-Demand. Le même repli est démontré en T5, par la limite Spot.
9. **Quelles charges ne faut-il pas mettre sur Spot ?** Bases de données à instance unique, traitements longs non reprenables, contrôleurs critiques comme Karpenter ou la supervision. Ils sont ici sur le nœud On-Demand.
10. **Le Spot réduit-il le coût du plan de contrôle EKS ?** Non. Il reste à 0,10 $/h. L'économie porte sur les nœuds de calcul.
11. **Combien a coûté le projet, et quelle économie avez-vous mesurée ?** Coût réel [Cost Explorer]. Économie de [Y] % sur les nœuds applicatifs. Projection à 10 nœuds : [chiffres du script].
12. **Pourquoi des sous-réseaux publics ? Est-ce sûr ?**
   - C'est un choix d'économie : pas de NAT Gateway.
   - Les security groups n'autorisent que le trafic du cluster.
   - En production, on utiliserait des sous-réseaux privés avec une NAT Gateway ou des endpoints VPC.
13. **Comment avez-vous simulé une interruption ? Quelle différence avec FIS ?**
   - Avec SQS, nous injectons le message qu'EventBridge produirait : Karpenter suit le même chemin, mais c'est lui qui termine l'instance.
   - Avec FIS, c'est EC2 qui interrompt réellement l'instance. C'est un test de bout en bout, payant au temps d'action.
14. **Pourquoi Terraform et eksctl ensemble ?**
   - eksctl est l'outil officiel du cycle de vie d'un cluster EKS.
   - Terraform gère des ressources indépendantes du cluster (ECR, budget, FIS), qui survivent à sa suppression à chaque séance.
15. **Qu'est-ce que la consolidation ?** Karpenter supprime les nœuds vides et remplace un nœud par un nœud moins cher si les pods y tiennent. C'est pourquoi le nœud On-Demand de repli redevient Spot.
16. **Qu'est-ce que `price-capacity-optimized` ?** Une stratégie d'allocation Spot qui choisit les pools à la fois les moins chers et les moins susceptibles d'être interrompus.
17. **Comment passer à l'échelle en production ?**
   - Quotas plus élevés, 3 zones.
   - Instances Graviton.
   - Savings Plans pour la base stable.
   - Sous-réseaux privés.
   - GitOps.
   - Alertes Prometheus.
   - Plusieurs NodePools par type de charge.
18. **Pourquoi le nœud système est-il On-Demand ?** Il héberge les composants qui gèrent et mesurent les interruptions (Karpenter, Prometheus, la sonde). Ils ne doivent pas en subir eux-mêmes.

---

## 13. Checklist finale de livraison

**Technique**
- [ ] Dépôt GitHub propre : README, aucun secret, `.gitignore`, CI verte, commits des deux membres
- [ ] Tous les tests T1 à T5 réalisés, tableaux de la section 6 remplis, journaux dans `results/` (hors Git, mais copiés dans le rapport)
- [ ] `99-cleanup.sh --all` exécuté, console vérifiée vide, budget supprimé ou conservé selon votre choix

**Rapport**
- [ ] Page de garde complète (liens GitHub et vidéo)
- [ ] Résumé et abstract, sommaires, abréviations
- [ ] Les 4 chapitres, conclusion et webographie
- [ ] Figures numérotées et citées dans le texte
- [ ] Chiffres réels à la place de tous les [X], [Y], [Z]
- [ ] Orthographe relue par l'autre membre, export PDF

**Présentation**
- [ ] 14-15 diapositives, timing de 12 à 15 minutes respecté
- [ ] Deux répétitions faites
- [ ] PDF de secours prêt
- [ ] Réponses de la section 12 maîtrisées par les deux membres

**Vidéo**
- [ ] Durée de 8 à 10 minutes, son clair, aucun secret visible
- [ ] T2 (ou T3) montré en entier, sonde à 100 %
- [ ] Coûts et nettoyage montrés
- [ ] Lien testé depuis un autre compte

---

## 14. Références

- Karpenter, *Getting Started with Karpenter* (version 1.15) — https://karpenter.sh/docs/getting-started/getting-started-with-karpenter/
- Karpenter, *Disruption* (interruption, consolidation) — https://karpenter.sh/docs/concepts/disruption/
- Karpenter, *Scheduling* — https://karpenter.sh/docs/concepts/scheduling/
- Karpenter, matrice de compatibilité — https://karpenter.sh/docs/upgrading/compatibility/
- Amazon EKS, versions de Kubernetes — https://docs.aws.amazon.com/eks/latest/userguide/kubernetes-versions.html
- Amazon EKS, tarifs — https://aws.amazon.com/eks/pricing/
- Amazon EKS, add-ons communautaires (metrics-server) — https://docs.aws.amazon.com/eks/latest/userguide/community-addons.html
- eksctl, instances Spot — https://docs.aws.amazon.com/eks/latest/eksctl/spot-instances.html
- Amazon EC2, quotas Spot — https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/using-spot-limits.html
- Amazon EC2, recommandations de rééquilibrage — https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/rebalance-recommendations.html
- Amazon EC2, déclencher une interruption Spot — https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/initiate-a-spot-instance-interruption.html
- AWS, stratégie *price-capacity-optimized* — https://aws.amazon.com/blogs/compute/introducing-price-capacity-optimized-allocation-strategy-for-ec2-spot-instances/
- AWS FIS, tutoriel interruption Spot — https://docs.aws.amazon.com/fis/latest/userguide/fis-tutorial-spot-interruptions.html
- AWS FIS, tarifs — https://aws.amazon.com/fis/pricing/
- AWS, plans Free et Paid — https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html
- AWS, SCP de la nouvelle expérience de compte — https://docs.aws.amazon.com/accounts/latest/reference/scps-and-rcps-for-projects.html
- AWS, tarification des IPv4 publiques — https://aws.amazon.com/blogs/aws/new-aws-public-ipv4-address-charge-public-ip-insights/
- AWS, *Run Kubernetes clusters for less* (EKS + Spot) — https://aws.amazon.com/getting-started/hands-on/amazon-eks-with-spot-instances
- kube-prometheus-stack — https://github.com/prometheus-community/helm-charts
- eks-node-viewer — https://github.com/awslabs/eks-node-viewer
- Spot Instance Advisor — https://aws.amazon.com/ec2/spot/instance-advisor/

---

## Annexes : code source complet

### Annexe A — Application `spot-demo`

**`app/app.py`**

```python
#!/usr/bin/env python3
"""spot-demo : petite application web de démonstration (bibliothèque standard Python uniquement).

Chaque réponse indique quel pod a répondu et sur quel nœud il tourne
(Spot ou On-Demand, type d'instance, zone, NodePool).

Points d'entrée :
  /         une ligne de texte (ou une page HTML si le navigateur demande du HTML)
  /healthz  liveness : le processus répond
  /readyz   readiness : 503 pendant l'arrêt gracieux (le pod sort du Service)
  /burn?ms= consomme du CPU pendant ms millisecondes (tests d'autoscaling, max 2000)
  /metrics  métriques au format Prometheus
"""
import json
import os
import signal
import ssl
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PORT = int(os.environ.get("PORT", "8080"))
POD_NAME = os.environ.get("POD_NAME", "local")
NODE_NAME = os.environ.get("NODE_NAME", "")
DRAIN_SECONDS = float(os.environ.get("DRAIN_SECONDS", "3"))
SA_DIR = "/var/run/secrets/kubernetes.io/serviceaccount"
KNOWN_PATHS = {"/", "/healthz", "/readyz", "/burn", "/metrics"}

STATE = {"ready": True, "started": time.time()}
LOCK = threading.Lock()
REQUESTS = {}  # (chemin, code HTTP) -> nombre de requêtes


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} [{POD_NAME}] {msg}", flush=True)


def fetch_node_labels(node_name):
    """Lit les labels du nœud via l'API Kubernetes (le ServiceAccount a le droit 'get nodes')."""
    host = os.environ.get("KUBERNETES_SERVICE_HOST")
    if not node_name or not host:
        return {}
    port = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
    try:
        with open(f"{SA_DIR}/token", encoding="utf-8") as f:
            token = f.read().strip()
        ctx = ssl.create_default_context(cafile=f"{SA_DIR}/ca.crt")
        req = urllib.request.Request(
            f"https://{host}:{port}/api/v1/nodes/{node_name}",
            headers={"Authorization": f"Bearer {token}"},
        )
        with urllib.request.urlopen(req, context=ctx, timeout=5) as resp:
            return json.load(resp).get("metadata", {}).get("labels", {})
    except Exception as exc:  # l'application reste utilisable sans ces informations
        log(f"labels du nœud indisponibles : {exc}")
        return {}


def describe_node(labels):
    capacity = labels.get("karpenter.sh/capacity-type") or labels.get("eks.amazonaws.com/capacityType", "inconnu")
    return {
        "node": NODE_NAME or "local",
        "capacity_type": capacity.lower().replace("_", "-"),  # SPOT -> spot, ON_DEMAND -> on-demand
        "instance_type": labels.get("node.kubernetes.io/instance-type", "inconnu"),
        "zone": labels.get("topology.kubernetes.io/zone", "inconnue"),
        "nodepool": labels.get("karpenter.sh/nodepool") or labels.get("eks.amazonaws.com/nodegroup", "-"),
    }


NODE = describe_node(fetch_node_labels(NODE_NAME))


def summary_line():
    return (f"pod={POD_NAME} node={NODE['node']} capacity={NODE['capacity_type']} "
            f"type={NODE['instance_type']} zone={NODE['zone']} nodepool={NODE['nodepool']}")


def burn_cpu(ms):
    end = time.perf_counter() + ms / 1000.0
    n = 0
    while time.perf_counter() < end:
        n += 1
    return n


def render_metrics():
    labels = (f'capacity_type="{NODE["capacity_type"]}",instance_type="{NODE["instance_type"]}",'
              f'zone="{NODE["zone"]}",nodepool="{NODE["nodepool"]}"')
    with LOCK:
        items = sorted(REQUESTS.items())
    lines = ["# HELP spotdemo_requests_total Requetes HTTP servies par ce pod.",
             "# TYPE spotdemo_requests_total counter"]
    for (path, code), count in items:
        lines.append(f'spotdemo_requests_total{{path="{path}",code="{code}",{labels}}} {count}')
    lines += [
        "# HELP spotdemo_info Informations sur le noeud qui heberge ce pod.",
        "# TYPE spotdemo_info gauge",
        f"spotdemo_info{{{labels}}} 1",
        "# HELP spotdemo_ready 1 si le pod accepte du trafic, 0 pendant l'arret gracieux.",
        "# TYPE spotdemo_ready gauge",
        f"spotdemo_ready {1 if STATE['ready'] else 0}",
        "# HELP spotdemo_uptime_seconds Duree de vie du pod en secondes.",
        "# TYPE spotdemo_uptime_seconds gauge",
        f"spotdemo_uptime_seconds {time.time() - STATE['started']:.0f}",
    ]
    return "\n".join(lines) + "\n"


def render_html():
    color = "#1f9d55" if NODE["capacity_type"] == "spot" else "#2b6cb0"
    rows = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in
                   [("Pod", POD_NAME), ("Nœud", NODE["node"]), ("Type d'instance", NODE["instance_type"]),
                    ("Zone", NODE["zone"]), ("NodePool", NODE["nodepool"])])
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="2"><title>spot-demo</title>
<style>body{{font-family:system-ui,sans-serif;margin:3rem;color:#1a202c}}
.badge{{display:inline-block;padding:.6rem 1.2rem;border-radius:.5rem;color:#fff;background:{color};font-size:2rem}}
table{{margin-top:1.5rem;border-collapse:collapse}}th,td{{text-align:left;padding:.4rem 1rem;border-bottom:1px solid #e2e8f0}}</style>
</head><body><h1>Kubernetes sur EC2 Spot — ENSAH</h1>
<div class="badge">{NODE["capacity_type"].upper()}</div><table>{rows}</table></body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "spot-demo/1.0"

    def _send(self, code, body, ctype="text/plain; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        path = urlparse(self.path).path
        with LOCK:
            key = (path if path in KNOWN_PATHS else "autre", code)
            REQUESTS[key] = REQUESTS.get(key, 0) + 1

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/healthz":
            return self._send(200, "ok\n")
        if url.path == "/readyz":
            return self._send(200, "ready\n") if STATE["ready"] else self._send(503, "draining\n")
        if url.path == "/metrics":
            return self._send(200, render_metrics(), "text/plain; version=0.0.4; charset=utf-8")
        if url.path == "/burn":
            try:
                ms = max(0, min(int(parse_qs(url.query).get("ms", ["100"])[0]), 2000))
            except ValueError:
                return self._send(400, "parametre ms invalide\n")
            burn_cpu(ms)
            return self._send(200, f"burn={ms}ms {summary_line()}\n")
        if url.path == "/":
            if "text/html" in self.headers.get("Accept", ""):
                return self._send(200, render_html(), "text/html; charset=utf-8")
            return self._send(200, summary_line() + "\n")
        return self._send(404, "not found\n")

    def log_message(self, fmt, *args):  # pas de journal par requête (trop verbeux)
        pass


def main():
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.daemon_threads = True

    def on_signal(signum, _frame):
        if not STATE["ready"]:
            return
        log(f"signal {signum} reçu : readiness=503 puis arrêt dans {DRAIN_SECONDS:.0f}s")
        STATE["ready"] = False

        def stop():
            time.sleep(DRAIN_SECONDS)
            server.shutdown()

        threading.Thread(target=stop, daemon=True).start()

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    log(f"démarrage sur le port {PORT} — {summary_line()}")
    server.serve_forever()
    server.server_close()
    log("arrêt propre terminé")


if __name__ == "__main__":
    main()
```

**`app/.dockerignore`**

```text
__pycache__/
*.pyc
Dockerfile
.dockerignore
```


Tester l'application en local, sans cluster :
```bash
PORT=8080 python3 app/app.py &
curl -s localhost:8080/ ; curl -s localhost:8080/metrics | head ; curl -s "localhost:8080/burn?ms=200"
kill %1     # observe l'arrêt gracieux : « readiness=503 puis arrêt »
```

### Annexe B — Vérification du compte

**`scripts/00-check-account.sh`**

```bash
#!/usr/bin/env bash
# Vérifie le compte AWS AVANT de commencer : identité, quotas vCPU, droit de lancer des instances Spot.
set -uo pipefail
REGION="${AWS_DEFAULT_REGION:-us-east-1}"

echo "== Identité AWS utilisée"
aws sts get-caller-identity --output table || { echo "AWS CLI non configurée (aws configure)"; exit 1; }

echo "== Quotas EC2 (vCPU) dans ${REGION}"
for code in L-1216C47A L-34B43A08; do   # On-Demand standard | Spot standard
  aws service-quotas get-service-quota --region "${REGION}" --service-code ec2 --quota-code "${code}" \
    --query 'Quota.[QuotaName,Value]' --output text
done

echo "== Test à blanc (dry-run) : le compte peut-il lancer une instance Spot ?"
AMI=$(aws ssm get-parameter --region "${REGION}" \
  --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
  --query Parameter.Value --output text)
OUT=$(aws ec2 run-instances --region "${REGION}" --dry-run --image-id "${AMI}" \
  --instance-type t3.micro --instance-market-options 'MarketType=spot' 2>&1)
if grep -q "DryRunOperation" <<<"${OUT}"; then
  echo "OK : les instances Spot sont autorisées sur ce compte."
else
  echo "ATTENTION : lancement Spot refusé :"
  echo "${OUT}"
  echo "-> Si le message mentionne une 'explicit deny' / 'service control policy' : passez le compte"
  echo "   au Paid plan (Console > Billing > Upgrade plan). Les crédits restants restent utilisables."
fi
```


### Annexe C — Tableau de bord Grafana « as code »

**`monitoring/gen_dashboard.py`**

```python
#!/usr/bin/env python3
"""Génère monitoring/dashboard-spot.json (tableau de bord Grafana "as code").
Usage : python3 monitoring/gen_dashboard.py monitoring/dashboard-spot.json
"""
import json, sys

DS = {"type": "prometheus", "uid": "${datasource}"}
KN = 'kube_node_labels{label_karpenter_sh_capacity_type!=""}'
COST_ACTUAL = (
    'sum(\n'
    '  max by (instance_type, capacity_type, zone) (karpenter_cloudprovider_instance_type_offering_price_estimate)\n'
    '  * on (instance_type, capacity_type, zone)\n'
    '  count by (instance_type, capacity_type, zone) (\n'
    '    label_replace(label_replace(label_replace(' + KN + ',\n'
    '      "instance_type", "$1", "label_node_kubernetes_io_instance_type", "(.+)"),\n'
    '      "capacity_type", "$1", "label_karpenter_sh_capacity_type", "(.+)"),\n'
    '      "zone", "$1", "label_topology_kubernetes_io_zone", "(.+)")\n'
    '  )\n'
    ')'
)
COST_OD = (
    'sum(\n'
    '  max by (instance_type) (karpenter_cloudprovider_instance_type_offering_price_estimate{capacity_type="on-demand"})\n'
    '  * on (instance_type)\n'
    '  count by (instance_type) (\n'
    '    label_replace(' + KN + ', "instance_type", "$1", "label_node_kubernetes_io_instance_type", "(.+)")\n'
    '  )\n'
    ')'
)

panels = []
def add(p):
    p["id"] = len(panels) + 1
    p["datasource"] = DS
    panels.append(p)

def stat(title, expr, x, y, w=4, h=4, unit="none", decimals=None, desc=""):
    fc = {"defaults": {"unit": unit, "color": {"mode": "thresholds"},
                       "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}]}},
          "overrides": []}
    if decimals is not None:
        fc["defaults"]["decimals"] = decimals
    add({"type": "stat", "title": title, "description": desc,
         "gridPos": {"h": h, "w": w, "x": x, "y": y},
         "targets": [{"refId": "A", "expr": expr, "instant": False, "range": True}],
         "fieldConfig": fc,
         "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                     "colorMode": "value", "graphMode": "area", "justifyMode": "auto",
                     "textMode": "auto", "orientation": "auto"}})

def ts(title, targets, x, y, w=12, h=8, unit="none", desc="", stack=False):
    add({"type": "timeseries", "title": title, "description": desc,
         "gridPos": {"h": h, "w": w, "x": x, "y": y},
         "targets": [{"refId": chr(65 + i), "expr": e, "legendFormat": l} for i, (e, l) in enumerate(targets)],
         "fieldConfig": {"defaults": {"unit": unit,
                                      "custom": {"drawStyle": "line", "lineWidth": 2, "fillOpacity": 15,
                                                 "showPoints": "never", "spanNulls": True,
                                                 "stacking": {"mode": "normal" if stack else "none", "group": "A"}}},
                         "overrides": []},
         "options": {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
                     "tooltip": {"mode": "multi", "sort": "desc"}}})

# Ligne 1 : état et coûts
stat("Nœuds Spot", 'count(kube_node_labels{label_karpenter_sh_capacity_type="spot"}) or vector(0)', 0, 0)
stat("Nœuds On-Demand (repli Karpenter)", 'count(kube_node_labels{label_karpenter_sh_capacity_type="on-demand"}) or vector(0)', 4, 0)
stat("Nœuds système (On-Demand)", 'count(kube_node_labels{label_role="system"}) or vector(0)', 8, 0)
stat("Coût nœuds Karpenter ($/h)", COST_ACTUAL, 12, 0, unit="currencyUSD", decimals=4,
     desc="Somme des prix estimés par Karpenter pour les nœuds qu'il a lancés (Spot + repli On-Demand).")
stat("Même capacité en On-Demand ($/h)", COST_OD, 16, 0, unit="currencyUSD", decimals=4,
     desc="Coût qu'auraient les mêmes types d'instances au tarif On-Demand.")
stat("Économie réalisée (%)", "(1 - (" + COST_ACTUAL + ") / (" + COST_OD + ")) * 100", 20, 0, unit="percent", decimals=1)

# Ligne 2
ts("Nœuds Karpenter par type de capacité",
   [('count by (label_karpenter_sh_capacity_type) (' + KN + ')', "{{label_karpenter_sh_capacity_type}}")], 0, 4, stack=True)
ts("Requêtes/s servies, par type de capacité du nœud",
   [('sum by (capacity_type) (rate(spotdemo_requests_total{path="/"}[1m]))', "{{capacity_type}}")], 12, 4, unit="reqps", stack=True)

# Ligne 3
ts("Pods spot-demo disponibles",
   [('sum(kube_deployment_status_replicas_available{namespace="demo",deployment="spot-demo"})', "disponibles"),
    ('sum(kube_deployment_spec_replicas{namespace="demo",deployment="spot-demo"})', "souhaités"),
    ('sum(kube_pod_status_phase{namespace="demo",phase="Pending"})', "Pending (namespace demo)")], 0, 12)
ts("Messages d'interruption reçus par Karpenter (file SQS)",
   [('sum by (message_type) (increase(karpenter_interruption_received_messages_total[5m]))', "{{message_type}}")], 12, 12,
   desc="spot_interrupted, rebalance_recommendation, instance_terminated, ...")

# Ligne 4
ts("Nœuds perturbés par Karpenter (raison)",
   [('sum by (reason, capacity_type) (increase(karpenter_nodeclaims_disrupted_total[10m]))', "{{reason}} / {{capacity_type}}")], 0, 20)
ts("Nœuds créés / terminés par Karpenter",
   [('sum by (nodepool) (increase(karpenter_nodeclaims_created_total[10m]))', "créés — {{nodepool}}"),
    ('sum by (nodepool) (increase(karpenter_nodeclaims_terminated_total[10m]))', "terminés — {{nodepool}}")], 12, 20)

dash = {
    "title": "ENSAH — Kubernetes sur EC2 Spot",
    "uid": "ensah-spot-k8s",
    "description": "Projet n°2 — Cloud Computing / DataOps / MLOps (ENSAH 2026-2027)",
    "tags": ["spot", "karpenter", "ensah"],
    "timezone": "browser",
    "editable": True,
    "schemaVersion": 39,
    "version": 1,
    "refresh": "10s",
    "time": {"from": "now-1h", "to": "now"},
    "templating": {"list": [{"name": "datasource", "label": "Source", "type": "datasource",
                              "query": "prometheus", "current": {}, "hide": 0, "refresh": 1,
                              "regex": "", "options": []}]},
    "annotations": {"list": []},
    "panels": panels,
}
json.dump(dash, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("panels:", len(panels))
```


Les requêtes PromQL du tableau sont faciles à réutiliser dans Prometheus ou dans d'autres panneaux :
- **nœuds par capacité** : `count by (label_karpenter_sh_capacity_type) (kube_node_labels{label_karpenter_sh_capacity_type!=""})`
- **trafic par capacité** : `sum by (capacity_type) (rate(spotdemo_requests_total{path="/"}[1m]))`
- **interruptions reçues** : `sum by (message_type) (increase(karpenter_interruption_received_messages_total[5m]))`
- **perturbations** : `sum by (reason, capacity_type) (increase(karpenter_nodeclaims_disrupted_total[10m]))`

### Annexe D — Manifestes et scripts de test complémentaires

**`k8s/00-namespace.yaml`**

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: demo
  labels:
    project: ensah-spot-k8s
```

**`k8s/70-hpa.yaml`**

```yaml
# (Optionnel) Autoscaling horizontal : 6 à 12 pods selon l'utilisation CPU (cible 60 % des requests)
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: spot-demo
  namespace: demo
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: spot-demo
  minReplicas: 6
  maxReplicas: 12
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 60
```

**`k8s/80-inflate.yaml`**

```yaml
# Charge "vide" (image pause) qui réserve 1 vCPU par pod : sert à forcer Karpenter à créer des nœuds.
# kubectl -n demo scale deploy/inflate --replicas=1   (puis 0 pour observer la consolidation)
apiVersion: apps/v1
kind: Deployment
metadata:
  name: inflate
  namespace: demo
spec:
  replicas: 0
  selector:
    matchLabels:
      app: inflate
  template:
    metadata:
      labels:
        app: inflate
    spec:
      terminationGracePeriodSeconds: 0
      nodeSelector:
        workload: apps
      securityContext:
        runAsUser: 1000
        runAsGroup: 3000
        fsGroup: 2000
      containers:
        - name: inflate
          image: public.ecr.aws/eks-distro/kubernetes/pause:3.7
          resources:
            requests:
              cpu: "1"
          securityContext:
            allowPrivilegeEscalation: false
```

**`k8s/90-load.yaml`**

```yaml
# (Optionnel) Générateur de charge pour le test HPA : chaque pod appelle /burn en boucle.
# kubectl -n demo scale deploy/load --replicas=4   (puis 0)
apiVersion: apps/v1
kind: Deployment
metadata:
  name: load
  namespace: demo
spec:
  replicas: 0
  selector:
    matchLabels:
      app: load
  template:
    metadata:
      labels:
        app: load
    spec:
      nodeSelector:
        role: system
      securityContext:
        runAsNonRoot: true
        runAsUser: 65534
      containers:
        - name: load
          image: public.ecr.aws/docker/library/busybox:1.37
          command: ["/bin/sh", "-c"]
          args:
            - while true; do wget -q -O /dev/null -T 5 "http://spot-demo.demo.svc.cluster.local/burn?ms=150"; done
          resources:
            requests:
              cpu: 10m
              memory: 16Mi
```

**`scripts/fis-interrupt.sh`**

```bash
#!/usr/bin/env bash
# Test T3 — VRAIE interruption Spot avec AWS FIS (modèle créé par Terraform, Paid plan requis).
# EC2 envoie une recommandation de rééquilibrage + l'avis d'interruption, puis reprend l'instance 2 min après.
set -euo pipefail
cd "$(dirname "$0")/.."

TEMPLATE_ID="$(terraform -chdir=terraform output -raw fis_template_id)"
[ -n "${TEMPLATE_ID}" ] || { echo "Modèle FIS absent (enable_fis = false)."; exit 1; }

EXP_ID="$(aws fis start-experiment --experiment-template-id "${TEMPLATE_ID}" --query 'experiment.id' --output text)"
echo "$(date -u +%H:%M:%S) UTC — expérience FIS ${EXP_ID} lancée"
for _ in $(seq 1 40); do
  STATUS="$(aws fis get-experiment --id "${EXP_ID}" --query 'experiment.state.status' --output text)"
  echo "$(date -u +%H:%M:%S) état FIS : ${STATUS}"
  case "${STATUS}" in completed|stopped|failed) break ;; esac
  sleep 10
done
aws fis get-experiment --id "${EXP_ID}" --query 'experiment.state' --output table
```

**`scripts/terminate-node.sh`**

```bash
#!/usr/bin/env bash
# Test T4 — Perte BRUTALE d'un nœud (aucun préavis) : on termine directement l'instance EC2.
# Sert de point de comparaison avec T2/T3, où le préavis de 2 minutes est exploité.
# Usage : ./scripts/terminate-node.sh [NOM_DU_NOEUD]
set -euo pipefail

NODE="${1:-$(kubectl get nodes -l karpenter.sh/capacity-type=spot -o jsonpath='{.items[0].metadata.name}')}"
[ -n "${NODE}" ] || { echo "Aucun nœud Spot Karpenter trouvé."; exit 1; }
INSTANCE_ID="$(kubectl get node "${NODE}" -o jsonpath='{.spec.providerID}' | awk -F/ '{print $NF}')"

echo "$(date -u +%H:%M:%S) UTC — terminaison brutale de ${NODE} (${INSTANCE_ID})"
aws ec2 terminate-instances --instance-ids "${INSTANCE_ID}" \
  --query 'TerminatingInstances[0].CurrentState.Name' --output text
```


### Annexe E — Fichiers du dépôt

**`README.md`**

````markdown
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
````

**`.gitignore`**

```text
# Terraform : état local, plans, cache des providers, variables personnelles
# (on versionne .terraform.lock.hcl : il fige les versions des providers)
.terraform/
*.tfstate
*.tfstate.*
*.tfplan
tfplan
*.tfvars
*.tfvars.json
crash.log
crash.*.log
override.tf
override.tf.json
*_override.tf
*_override.tf.json

# Fichiers générés
*.rendered.yaml
monitoring/karpenter-*-dashboard.json
results/

# Python
__pycache__/
*.py[cod]
.venv/
venv/

# Secrets et identifiants : ne JAMAIS versionner
.env
.env.*
env.local.sh
*.pem
*.key
*.p12
*.pfx
kubeconfig
*.kubeconfig
.kube/
.aws/
credentials

# Éditeurs et systèmes
.vscode/
.idea/
*.swp
*.swo
*~
.DS_Store
Thumbs.db
desktop.ini
```

**`.gitattributes`**

```text
# Force LF everywhere: bash scripts run on Linux/WSL/macOS (CRLF breaks them)
* text=auto eol=lf
# Binary files: never convert
*.png binary
*.jpg binary
*.jpeg binary
*.gif binary
*.ico binary
*.pdf binary
*.zip binary
*.gz binary
*.mp4 binary
*.pptx binary
*.docx binary
*.xlsx binary
```


### Annexe F — Variante de comparaison : groupe de nœuds géré Spot (sans Karpenter)

Cette variante répond à la question « et sans Karpenter ? ». Elle sert aussi de solution de repli dans un environnement où EC2 Fleet est indisponible, comme un Learner Lab. EKS crée un Auto Scaling Group configuré selon les bonnes pratiques Spot :
- stratégie **capacity-optimized**,
- **Capacity Rebalancing** : sur une recommandation de rééquilibrage, l'ASG lance un remplaçant et EKS vide l'ancien nœud.

En revanche, la liste d'instances est **figée** et la mise à l'échelle demande Cluster Autoscaler, ou une commande manuelle.

**`cluster/nodegroup-spot-mng.yaml`**

```yaml
# (Variante / comparaison) Groupe de nœuds Spot GÉRÉ par EKS, sans Karpenter.
# EKS configure l'Auto Scaling Group avec la stratégie capacity-optimized et le Capacity Rebalancing.
# Création : envsubst '${CLUSTER_NAME} ${AWS_DEFAULT_REGION}' < cluster/nodegroup-spot-mng.yaml > /tmp/ng.yaml
#            eksctl create nodegroup -f /tmp/ng.yaml
# Suppression : eksctl delete nodegroup --cluster ${CLUSTER_NAME} --name spot-mng --wait
apiVersion: eksctl.io/v1alpha5
kind: ClusterConfig
metadata:
  name: ${CLUSTER_NAME}
  region: ${AWS_DEFAULT_REGION}
managedNodeGroups:
- name: spot-mng
  spot: true
  instanceTypes: ["c5.large", "c6i.large", "c6a.large", "m5.large", "m6i.large", "m6a.large"]
  amiFamily: AmazonLinux2023
  desiredCapacity: 1        # 2 vCPU : attention au quota Spot (partagé avec Karpenter)
  minSize: 0
  maxSize: 2
  volumeSize: 20
  volumeType: gp3
  labels:
    workload: apps-mng
  tags:
    project: ensah-spot-k8s
```


```bash
kubectl -n demo scale deploy/spot-demo --replicas=3     # libère du quota Spot (le quota est partagé avec Karpenter)
envsubst '${CLUSTER_NAME} ${AWS_DEFAULT_REGION}' < cluster/nodegroup-spot-mng.yaml > /tmp/ng.yaml
eksctl create nodegroup -f /tmp/ng.yaml
kubectl get nodes -L eks.amazonaws.com/capacityType,eks.amazonaws.com/nodegroup
kubectl -n demo create deployment mng-test --image=public.ecr.aws/docker/library/nginx:stable --replicas=2
kubectl -n demo patch deployment mng-test -p '{"spec":{"template":{"spec":{"nodeSelector":{"workload":"apps-mng"}}}}}'
# Interruption : console EC2 > Spot Requests > instance du groupe spot-mng > Actions > Initiate interruption
# Comparer : délai de remplacement, comportement du drain, choix de l'instance (liste figée ou calculée)
kubectl -n demo delete deployment mng-test
eksctl delete nodegroup --cluster "$CLUSTER_NAME" --name spot-mng --wait
kubectl -n demo scale deploy/spot-demo --replicas=6
```

---

*Document préparé pour le binôme ADERKANE Rida — EL ABIDI Mohamed Amine, ENSAH 2026/2027. Les versions, prix et quotas évoluent : vérifiez-les avant de lancer le projet et citez la date de vos relevés dans le rapport.*
