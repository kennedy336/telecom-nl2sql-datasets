"""Vérifie que les requêtes du dataset restent valides quand un opérateur change ses règles métier.

Pour chaque scénario, les règles sont modifiées dans une transaction qui est toujours
annulée à la fin (rien n'est enregistré). Chaque requête distincte du dataset est
réexécutée ; on compte les erreurs (attendu : 0) et les résultats qui changent
(preuve que la requête suit bien la règle au lieu d'un seuil écrit en dur).

Usage : python scripts/nl2sql/test_rule_robustness.py
Sortie : dataset/output/rule_robustness.json ; code 1 si une requête échoue.
"""
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))
from build_dataset import MAX_ROWS, result_hash  # noqa: E402
from dbconn import connect  # noqa: E402

OUT = ROOT / "dataset" / "output"

SCENARIOS = {
    "operateur_strict": {
        "description": "Churn silencieux et involontaire, dormants exclus des actifs, CA encaissé hors taxes (16 %), "
                       "ARPU sur les clients consommateurs, tolérance de paiement de 5 jours, base de churn au début de période.",
        "rules": {
            "churn.include_silent": "true", "churn.silent_after_days": "120",
            "churn.include_involuntary": "true", "churn.involuntary_unpaid_invoices": "2",
            "customers.dormant_counts_as_active": "false", "customers.dormancy_days": "60",
            "revenue.basis": "collected", "revenue.tax_rate_pct": "16",
            "revenue.arpu_exclude_inactive_months": "true", "billing.late_grace_days": "5",
            "churn.rate_base": "present_at_start",
        },
    },
    "segments_et_service": {
        "description": "Autres seuils de segmentation (6/24 mois, 50/90 USD), SLA plus exigeants (12/48/120 h), "
                       "CSAT à 5/5, incident long dès 12 h.",
        "rules": {
            "segmentation.tenure_new_max_months": "6", "segmentation.tenure_loyal_min_months": "24",
            "segmentation.value_low_max_usd": "50", "segmentation.value_high_min_usd": "90",
            "support.sla_high_hours": "12", "support.sla_medium_hours": "48", "support.sla_low_hours": "120",
            "support.csat_min_score": "5", "network.long_incident_hours": "12",
        },
    },
    "date_de_reference_mi_2025": {
        "description": "Indicateurs calculés au 30 juin 2025 au lieu du 31 décembre 2025.",
        "rules": {"general.reference_date": "2025-06-30"},
    },
}


def main():
    rows = [json.loads(l) for l in (OUT / "all.jsonl").read_text(encoding="utf-8").splitlines()]
    queries = {}
    for r in rows:
        queries.setdefault(r["sql"], r)
    report = {"requetes_distinctes": len(queries), "scenarios": {}}
    failed = False
    with connect("owner") as conn:
        for name, sc in SCENARIOS.items():
            errors, changed, changed_by_dep = [], 0, Counter()
            try:
                conn.execute("SET LOCAL statement_timeout = '30s'")
                for key, value in sc["rules"].items():
                    n = conn.execute("UPDATE rules.business_rules SET value = %s WHERE rule_key = %s", (value, key)).rowcount
                    assert n == 1, key
                for sql, r in queries.items():
                    conn.execute("SAVEPOINT q")
                    try:
                        cur = conn.execute(sql)
                        res = cur.fetchmany(MAX_ROWS + 1)
                        conn.execute("RELEASE SAVEPOINT q")
                    except Exception as e:  # noqa: BLE001
                        conn.execute("ROLLBACK TO SAVEPOINT q")
                        errors.append({"id": r["id"], "erreur": str(e).splitlines()[0][:200]})
                        continue
                    if result_hash(res, r["order_matters"]) != r["result_hash"]:
                        changed += 1
                        changed_by_dep["avec_regles" if r["uses_business_rules"] else "sans_regles"] += 1
            finally:
                conn.rollback()  # les règles ne sont jamais modifiées durablement
            dep = sum(1 for r in queries.values() if r["uses_business_rules"])
            report["scenarios"][name] = {
                "description": sc["description"], "regles_modifiees": sc["rules"],
                "erreurs": len(errors), "exemples_erreurs": errors[:10],
                "resultats_modifies": changed,
                "resultats_modifies_parmi_requetes_avec_regles": changed_by_dep["avec_regles"],
                "requetes_avec_regles": dep,
                "resultats_modifies_parmi_requetes_sans_regles": changed_by_dep["sans_regles"],
            }
            failed |= bool(errors)
            print(f"{name:28s} erreurs={len(errors):3d}  résultats modifiés={changed:5d}"
                  f"  (dont requêtes avec règles : {changed_by_dep['avec_regles']} / {dep})")
    with connect("readonly") as conn:
        still_default = conn.execute("SELECT count(*) FROM rules.business_rules WHERE value <> default_value").fetchone()[0]
    report["regles_revenues_aux_valeurs_par_defaut"] = still_default == 0
    (OUT / "rule_robustness.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Règles revenues aux valeurs par défaut :", still_default == 0)
    sys.exit(1 if failed or still_default else 0)


if __name__ == "__main__":
    main()
