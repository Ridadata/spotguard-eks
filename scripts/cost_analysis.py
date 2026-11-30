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
