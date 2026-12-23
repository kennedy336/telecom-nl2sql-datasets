"""Crée et peuple la base télécom de démonstration.

- Cœur : IBM Telco Customer Churn (sources/ibm_telco/dataset.csv, données d'exemple IBM, Apache 2.0).
- Extensions synthétiques, reproductibles (graine fixe), cohérentes avec le cœur :
  régions, forfaits, abonnements, usage, factures, paiements, tickets, sites,
  incidents et investissements réseau.

Usage : python telecom_db/build_database.py
"""
from __future__ import annotations

import calendar
import csv
import io
import math
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from dbconn import connect, load_env  # noqa: E402

SEED = 20251231
SNAPSHOT = date(2025, 12, 31)
WINDOW_START = date(2024, 1, 1)  # début de l'historique facturation/usage/tickets
IBM_CSV = ROOT / "sources" / "ibm_telco" / "dataset.csv"
SCHEMA_SQL = Path(__file__).with_name("schema.sql")
RULES_SQL = Path(__file__).with_name("business_rules.sql")

rng = random.Random(SEED)
# Flux séparé pour les clients dormants : le reste des données ne change pas.
rng_dormant = random.Random(SEED + 1)
DORMANT_RATE = 0.02  # part des clients actifs sans aucune consommation sur leurs derniers mois

# ---------------------------------------------------------------------------
# Outils de dates
# ---------------------------------------------------------------------------

def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y += d.year
    m += 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def month_start(d: date) -> date:
    return d.replace(day=1)


def months_between(start: date, end: date):
    """Premiers jours des mois de start à end inclus."""
    cur = month_start(start)
    while cur <= end:
        yield cur
        cur = add_months(cur, 1)


def rand_date(a: date, b: date) -> date:
    return a + timedelta(days=rng.randint(0, (b - a).days))


def rand_ts_in_day(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, rng.randint(7, 21), rng.randint(0, 59), rng.randint(0, 59))


def poisson(lam: float) -> int:
    # Knuth (lam petit)
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= L:
            return k
        k += 1


# ---------------------------------------------------------------------------
# Référentiels
# ---------------------------------------------------------------------------
# Provinces (population et superficie : ordres de grandeur, valeurs indicatives)
REGIONS = [
    (1, "Kinshasa", "Kinshasa", 17_000_000, 9_965),
    (2, "Haut-Katanga", "Lubumbashi", 6_000_000, 132_425),
    (3, "Kongo-Central", "Matadi", 6_500_000, 53_920),
    (4, "Nord-Kivu", "Goma", 8_900_000, 59_483),
    (5, "Sud-Kivu", "Bukavu", 6_800_000, 65_070),
    (6, "Kasaï-Oriental", "Mbuji-Mayi", 4_500_000, 9_545),
    (7, "Tshopo", "Kisangani", 2_900_000, 199_567),
    (8, "Kasaï-Central", "Kananga", 4_000_000, 59_111),
    (9, "Lualaba", "Kolwezi", 2_600_000, 121_308),
    (10, "Équateur", "Mbandaka", 1_900_000, 103_902),
]
# Poids de clientèle : forte concentration urbaine
REGION_CUSTOMER_WEIGHT = {1: 38, 2: 12, 3: 7, 4: 10, 5: 8, 6: 6, 7: 4, 8: 5, 9: 6, 10: 4}

PLANS = [
    # id, nom, type, techno, prix, data Go (None = illimité), lancement
    (1, "Mobile Essentiel 4G", "mobile", "4G", 8.00, 3.0, date(2016, 1, 1)),
    (2, "Mobile Plus 4G", "mobile", "4G", 15.00, 15.0, date(2016, 1, 1)),
    (3, "Mobile Pro 4G", "mobile", "4G", 25.00, 40.0, date(2018, 6, 1)),
    (4, "Mobile Max 5G", "mobile", "5G", 35.00, 80.0, date(2023, 6, 1)),
    (5, "Mobile Illimité 5G", "mobile", "5G", 50.00, None, date(2024, 3, 1)),
    (6, "Box DSL Start", "broadband", "DSL", 20.00, 150.0, date(2014, 1, 1)),
    (7, "Box DSL Confort", "broadband", "DSL", 30.00, None, date(2016, 9, 1)),
    (8, "Fibre 100 Mbps", "broadband", "Fiber optic", 45.00, None, date(2017, 3, 1)),
    (9, "Fibre 500 Mbps", "broadband", "Fiber optic", 65.00, None, date(2020, 1, 1)),
    (10, "Fibre 1 Gbps", "broadband", "Fiber optic", 90.00, None, date(2023, 1, 1)),
]


def yes_no(v: str):
    """'Yes'/'No' -> bool ; 'No phone service' / 'No internet service' -> None."""
    if v == "Yes":
        return True
    if v == "No":
        return False
    return None


# ---------------------------------------------------------------------------
# Génération
# ---------------------------------------------------------------------------

def build_rows():
    rows = {k: [] for k in (
        "ref.regions", "catalog.plans", "crm.customers", "crm.contracts", "crm.customer_services",
        "crm.subscriptions", "billing.invoices", "billing.payments", "usage.monthly_usage",
        "support.tickets", "network.sites", "network.incidents", "network.investments")}

    rows["ref.regions"] = [list(r) for r in REGIONS]
    rows["catalog.plans"] = [list(p) for p in PLANS]

    with IBM_CSV.open(encoding="utf-8") as f:
        ibm = list(csv.DictReader(f))
    assert len(ibm) == 7043, len(ibm)

    region_ids = list(REGION_CUSTOMER_WEIGHT)
    region_w = list(REGION_CUSTOMER_WEIGHT.values())
    used_msisdn: set[str] = set()
    sub_id = inv_id = pay_id = tick_id = 0

    for idx, r in enumerate(ibm, start=1):
        cid = r["customerID"]
        tenure = int(r["tenure"])
        churned = r["Churn"] == "Yes"
        # Résiliations réparties sur 2024-2025, un peu plus en 2025
        if churned:
            year = 2025 if rng.random() < 0.56 else 2024
            churn_date = rand_date(date(year, 1, 1), date(year, 12, 31))
            ref_date = churn_date
        else:
            churn_date = None
            ref_date = SNAPSHOT
        signup = add_months(ref_date, -tenure)
        if tenure == 0:
            signup = rand_date(date(2025, 12, 1), SNAPSHOT)
        region = rng.choices(region_ids, region_w)[0]
        senior = r["SeniorCitizen"] == "1"

        rows["crm.customers"].append([
            cid, r["gender"], senior, r["Partner"] == "Yes", r["Dependents"] == "Yes", region,
            signup, tenure, "churned" if churned else "active", churn_date])

        total = r["TotalCharges"].strip()
        monthly = float(r["MonthlyCharges"])
        rows["crm.contracts"].append([
            idx, cid, r["Contract"], r["PaperlessBilling"] == "Yes", r["PaymentMethod"],
            monthly, float(total) if total else None, signup, churn_date])

        phone = r["PhoneService"] == "Yes"
        internet = r["InternetService"] if r["InternetService"] != "No" else "None"
        svc = {k: yes_no(r[k]) for k in (
            "MultipleLines", "OnlineSecurity", "OnlineBackup", "DeviceProtection",
            "TechSupport", "StreamingTV", "StreamingMovies")}
        rows["crm.customer_services"].append([
            cid, phone, svc["MultipleLines"], internet, svc["OnlineSecurity"], svc["OnlineBackup"],
            svc["DeviceProtection"], svc["TechSupport"], svc["StreamingTV"], svc["StreamingMovies"]])

        # --- Abonnements (lignes mobiles + accès Internet)
        status = "terminated" if churned else "active"
        n_lines = (1 + (rng.choice([1, 1, 2]) if svc["MultipleLines"] else 0)) if phone else 0
        for _ in range(n_lines):
            options = [p for p in PLANS if p[2] == "mobile" and p[6] <= signup]
            if senior:
                w = [3 if p[0] == 1 else 1 for p in options]
            else:
                w = [1 + (p[0] >= 3) for p in options]
            plan = rng.choices(options, w)[0]
            while True:
                msisdn = "+2438" + "".join(str(rng.randint(0, 9)) for _ in range(8))
                if msisdn not in used_msisdn:
                    used_msisdn.add(msisdn)
                    break
            sub_id += 1
            rows["crm.subscriptions"].append([sub_id, cid, plan[0], msisdn, signup, churn_date, status])
        if internet != "None":
            options = [p for p in PLANS if p[3] == internet and p[6] <= signup] or \
                      [min((p for p in PLANS if p[3] == internet), key=lambda p: p[6])]
            plan = rng.choice(options)
            sub_id += 1
            rows["crm.subscriptions"].append([sub_id, cid, plan[0], None, max(signup, plan[6]), churn_date, status])

        # --- Usage, factures, paiements, tickets sur la fenêtre 2024-2025
        last_day = churn_date or SNAPSHOT
        first = max(signup, WINDOW_START)
        months = list(months_between(first, last_day)) if first <= last_day else []
        base_mobile_gb = rng.lognormvariate(math.log(3.5), 0.6) * max(n_lines, 0)
        base_fixed_gb = {"DSL": 70.0, "Fiber optic": 160.0, "None": 0.0}[internet]
        if internet != "None":
            base_fixed_gb *= rng.lognormvariate(0, 0.35)
            base_fixed_gb *= (1.4 if svc["StreamingTV"] else 1.0) * (1.3 if svc["StreamingMovies"] else 1.0)
        base_voice = rng.lognormvariate(math.log(220), 0.5) * n_lines
        base_sms = rng.lognormvariate(math.log(35), 0.7) * n_lines
        travels = rng.random() < 0.06
        # Client dormant : toujours sous contrat et facturé, mais plus aucune consommation
        # sur ses 2 à 8 derniers mois (sert aux règles « client actif » et « churn silencieux »).
        dormant_from = None
        if not churned and len(months) > 8 and rng_dormant.random() < DORMANT_RATE:
            dormant_from = months[-rng_dormant.randint(2, 8)]

        late_p = 0.06 * (2.5 if r["PaymentMethod"] == "Electronic check" else 1.0) * (1.6 if churned else 1.0)
        unpaid_p = 0.008 * (2.0 if churned else 1.0)
        tick_rate = 0.035 * (2.4 if churned else 1.0) * (1.3 if internet == "Fiber optic" else 1.0) \
            * (1.25 if svc["TechSupport"] is False else 1.0) * (1.1 if senior else 1.0)

        for i, m in enumerate(months):
            trend = 1.0 + 0.012 * ((m.year - 2024) * 12 + m.month - 1)
            season = 1.08 if m.month in (12, 1, 7, 8) else 1.0
            data_gb = (base_mobile_gb + base_fixed_gb) * trend * season * rng.uniform(0.75, 1.25)
            if m.month == last_day.month and m.year == last_day.year and churned:
                data_gb *= last_day.day / 31
            roaming = round(rng.uniform(0.2, 4.0), 2) if (travels and rng.random() < 0.25 and n_lines) else 0.0
            usage_row = [cid, m, round(data_gb, 2), int(base_voice * rng.uniform(0.7, 1.3)),
                         int(base_sms * rng.uniform(0.5, 1.5)), roaming]
            if dormant_from and m >= dormant_from:
                usage_row[2:] = [0.0, 0, 0, 0.0]
            rows["usage.monthly_usage"].append(usage_row)

            # Facture du mois
            inv_id += 1
            issue = m + timedelta(days=4)
            due = issue + timedelta(days=20)
            months_left = len(months) - 1 - i
            lp = late_p * (2.0 if churned and months_left < 3 else 1.0)
            up = unpaid_p + (0.25 if churned and months_left == 0 else 0.0)
            u = rng.random()
            if u < up:
                inv_status = "unpaid"
            elif u < up + lp:
                inv_status = "paid_late"
            else:
                inv_status = "paid"
            pay_date = None
            if inv_status == "paid":
                pay_date = issue + timedelta(days=rng.randint(1, 20))
            elif inv_status == "paid_late":
                pay_date = due + timedelta(days=rng.randint(1, 45))
            if pay_date and pay_date > SNAPSHOT:
                inv_status, pay_date = ("unpaid", None) if inv_status == "paid_late" else (inv_status, SNAPSHOT)
            rows["billing.invoices"].append([inv_id, cid, m, monthly, issue, due, inv_status])
            if pay_date:
                pay_id += 1
                rows["billing.payments"].append([pay_id, inv_id, pay_date, monthly, r["PaymentMethod"]])

            # Tickets du mois
            month_end = min(add_months(m, 1) - timedelta(days=1), last_day)
            n_t = poisson(tick_rate * (2.5 if churned and months_left < 2 else 1.0))
            for _ in range(n_t):
                tick_id += 1
                opened = rand_ts_in_day(rand_date(m, month_end) if m <= month_end else m)
                cats = ["billing", "network", "technical", "commercial", "cancellation"]
                cw = [30, 25 * (1.3 if internet == "Fiber optic" else 1), 25, 15,
                      (25 if churned and months_left < 2 else 2)]
                cat = rng.choices(cats, cw)[0]
                channel = rng.choices(["call_center", "shop", "mobile_app", "web"],
                                      [45, 20 if not senior else 35, 20, 15])[0]
                prio = rng.choices(["low", "medium", "high"], [40, 45, 15])[0]
                open_p = 0.5 if opened.date() >= date(2025, 12, 15) else 0.02
                if rng.random() < open_p:
                    closed, score = None, None
                else:
                    hours = rng.lognormvariate(math.log({"low": 48, "medium": 24, "high": 8}[prio]), 0.8)
                    closed = opened + timedelta(hours=hours)
                    if rng.random() < 0.7:
                        mu = 2.6 if churned else 3.9
                        score = max(1, min(5, round(rng.gauss(mu, 1.0))))
                    else:
                        score = None
                rows["support.tickets"].append([tick_id, cid, opened, closed, cat, channel, prio, score])

    # --- Réseau : sites
    site_id = 0
    site_region = {}
    region_pop = {r[0]: r[3] for r in REGIONS}
    for reg_id, name, *_ in REGIONS:
        n_sites = int(25 + region_pop[reg_id] / 120_000)
        for _ in range(n_sites):
            site_id += 1
            five_g_ok = reg_id in (1, 2, 9)
            tech = rng.choices(["2G", "3G", "4G", "5G"], [10, 25, 55, 12 if five_g_ok else 0])[0]
            start = {"2G": date(2008, 1, 1), "3G": date(2012, 1, 1), "4G": date(2017, 1, 1), "5G": date(2023, 6, 1)}[tech]
            commissioning = rand_date(start, date(2025, 11, 30))
            status = rng.choices(["active", "maintenance", "decommissioned"],
                                 [90, 6, 4 if tech != "2G" else 20])[0]
            code = f"{name[:3].upper().replace('Ï', 'I').replace('É', 'E')}-{tech}-{site_id:04d}"
            rows["network.sites"].append([site_id, code, reg_id, tech, commissioning, status])
            site_region[site_id] = (reg_id, commissioning, status)

    # --- Réseau : incidents 2024-2025
    inc_id = 0
    for sid, (reg_id, commissioning, status) in site_region.items():
        start = max(commissioning, WINDOW_START)
        if start > SNAPSHOT:
            continue
        years = ((SNAPSHOT - start).days + 1) / 365
        n = poisson(3.0 * years * (1.4 if reg_id in (4, 5) else 1.0))
        for _ in range(n):
            inc_id += 1
            d = rand_date(start, SNAPSHOT)
            started = rand_ts_in_day(d)
            causes = ["power_outage", "fiber_cut", "equipment_failure", "weather", "vandalism"]
            w = [35, 20, 20, 15 * (1.5 if d.month in (3, 4, 10, 11, 12) else 1), 10 * (2.5 if reg_id in (4, 5) else 1)]
            cause = rng.choices(causes, w)[0]
            sev = rng.choices(["minor", "major", "critical"], [60, 30, 10])[0]
            hours = rng.lognormvariate(math.log({"minor": 2, "major": 6, "critical": 14}[sev]), 0.7)
            resolved = started + timedelta(hours=hours)
            if resolved > datetime(2025, 12, 31, 23, 59, 59):
                resolved = None
            impacted = int(rng.lognormvariate(math.log({"minor": 300, "major": 2500, "critical": 12000}[sev]), 0.6))
            rows["network.incidents"].append([inc_id, sid, started, resolved, sev, cause, impacted])

    # --- Réseau : investissements 2020-2025
    inv_net = 0
    for reg_id, *_ in REGIONS:
        scale = region_pop[reg_id] / 6_000_000
        for year in range(2020, 2026):
            for _ in range(rng.randint(3, 7)):
                inv_net += 1
                techs = ["4G", "Fiber optic"] + (["3G"] if year <= 2021 else []) + \
                        (["5G"] if year >= 2023 and reg_id in (1, 2, 9) else [])
                tech = rng.choice(techs)
                cat = rng.choices(["new_sites", "upgrade", "backbone", "maintenance"],
                                  [35, 30, 20 if tech == "Fiber optic" else 5, 15])[0]
                amount = round(rng.lognormvariate(math.log(400_000 * scale * (1.8 if tech == "5G" else 1)), 0.7), 2)
                rows["network.investments"].append([inv_net, reg_id, rand_date(date(year, 1, 1), date(year, 12, 31)), tech, cat, amount])

    return rows


# ---------------------------------------------------------------------------
# Chargement
# ---------------------------------------------------------------------------

def setup_roles_and_database(env):
    with connect("admin", dbname="postgres", autocommit=True) as conn:
        for role, pw in (("telecom_owner", env["OWNER_PASSWORD"]), ("telecom_readonly", env["READONLY_PASSWORD"])):
            exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
            verb = "ALTER" if exists else "CREATE"
            conn.execute(f"{verb} ROLE {role} WITH LOGIN PASSWORD %s".replace("%s", "'" + pw.replace("'", "''") + "'"))
        # Rôle (sans connexion) à attribuer aux personnes autorisées à modifier les règles métier
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'telecom_rules_admin'").fetchone():
            conn.execute("CREATE ROLE telecom_rules_admin NOLOGIN")
        conn.execute("DROP DATABASE IF EXISTS telecom WITH (FORCE)")
        conn.execute("CREATE DATABASE telecom OWNER telecom_owner ENCODING 'UTF8' TEMPLATE template0")
        conn.execute("ALTER ROLE telecom_readonly SET default_transaction_read_only = on")
        conn.execute("ALTER ROLE telecom_readonly SET statement_timeout = '15s'")
        conn.execute("ALTER DATABASE telecom SET timezone = 'Africa/Kinshasa'")
    with connect("admin", autocommit=True) as conn:
        conn.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")


def load(rows):
    with connect("owner") as conn:
        conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
        order = ["ref.regions", "catalog.plans", "crm.customers", "crm.contracts", "crm.customer_services",
                 "crm.subscriptions", "billing.invoices", "billing.payments", "usage.monthly_usage",
                 "support.tickets", "network.sites", "network.incidents", "network.investments"]
        with conn.cursor() as cur:
            for table in order:
                with cur.copy(f"COPY {table} FROM STDIN") as cp:
                    for row in rows[table]:
                        cp.write_row(row)
                print(f"{table:28s} {len(rows[table]):>8,d} lignes")
        # Règles métier et vues KPI (après les données : les vues en dépendent)
        conn.execute(RULES_SQL.read_text(encoding="utf-8"))
        print("Règles métier et vues KPI créées")
        schemas = "ref, catalog, crm, billing, usage, support, network, rules, kpi"
        conn.execute(f"GRANT USAGE ON SCHEMA {schemas} TO telecom_readonly")
        conn.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA {schemas} TO telecom_readonly")
        conn.execute("GRANT USAGE ON SCHEMA rules TO telecom_rules_admin")
        conn.execute("GRANT SELECT, UPDATE (value) ON rules.business_rules TO telecom_rules_admin")
        conn.execute("GRANT SELECT, INSERT ON rules.business_rules_history TO telecom_rules_admin")
        conn.commit()
        conn.autocommit = True
        conn.execute("ANALYZE")


def main():
    env = load_env()
    rows = build_rows()
    setup_roles_and_database(env)
    load(rows)
    print("Base 'telecom' prête.")


if __name__ == "__main__":
    main()
