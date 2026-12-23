"""Domaines de valeurs des emplacements (slots) des gabarits.

Chaque valeur porte sa forme française (pour la question) et sa forme SQL
(littéral exact stocké en base). Les attributs supplémentaires servent aux
accords du français (« dans le Haut-Katanga », « du Nord-Kivu »...).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class V:
    fr: str
    sql: str
    extra: dict = field(default_factory=dict, hash=False, compare=False)

    def __str__(self) -> str:
        return self.fr

    def __getattr__(self, name):
        try:
            return self.__dict__["extra"][name]
        except KeyError as exc:
            raise AttributeError(name) from exc


def q(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


# --- Provinces -------------------------------------------------------------
_REGIONS = [
    ("Kinshasa", "à Kinshasa", "de Kinshasa"),
    ("Haut-Katanga", "dans le Haut-Katanga", "du Haut-Katanga"),
    ("Kongo-Central", "dans le Kongo-Central", "du Kongo-Central"),
    ("Nord-Kivu", "dans le Nord-Kivu", "du Nord-Kivu"),
    ("Sud-Kivu", "dans le Sud-Kivu", "du Sud-Kivu"),
    ("Kasaï-Oriental", "dans le Kasaï-Oriental", "du Kasaï-Oriental"),
    ("Tshopo", "dans la Tshopo", "de la Tshopo"),
    ("Kasaï-Central", "dans le Kasaï-Central", "du Kasaï-Central"),
    ("Lualaba", "dans le Lualaba", "du Lualaba"),
    ("Équateur", "dans l'Équateur", "de l'Équateur"),
]
REGION = [V(n, q(n), {"dans": d, "de": de, "nom": n}) for n, d, de in _REGIONS]
REGION_5G = [r for r in REGION if r.fr in ("Kinshasa", "Haut-Katanga", "Lualaba")]


# --- Temps -----------------------------------------------------------------
_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
         "septembre", "octobre", "novembre", "décembre"]


def _year(y: int) -> V:
    return V(str(y), str(y), {"start": q(f"{y}-01-01"), "end": q(f"{y}-12-31"),
                              "next": q(f"{y + 1}-01-01"), "prev": str(y - 1)})


YEAR_ACTIVITY = [_year(y) for y in (2024, 2025)]          # factures, usage, tickets, incidents, résiliations
YEAR_SIGNUP = [_year(y) for y in range(2019, 2026)]        # inscriptions clients
YEAR_INVEST = [_year(y) for y in range(2020, 2026)]        # investissements réseau


def _month(y: int, m: int) -> V:
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return V(f"{_MOIS[m - 1]} {y}", q(f"{y}-{m:02d}-01"),
             {"next": q(f"{ny}-{nm:02d}-01"), "mois": _MOIS[m - 1], "annee": str(y)})


MONTH = [_month(y, m) for y in (2024, 2025) for m in range(1, 13)]

_TRIM = ["premier", "deuxième", "troisième", "quatrième"]


def _quarter(y: int, k: int) -> V:
    sm = 3 * (k - 1) + 1
    ny, nm = (y + 1, 1) if k == 4 else (y, sm + 3)
    return V(f"le {_TRIM[k - 1]} trimestre {y}", q(f"{y}-{sm:02d}-01"),
             {"start": q(f"{y}-{sm:02d}-01"), "next": q(f"{ny}-{nm:02d}-01"), "court": f"T{k} {y}"})


QUARTER = [_quarter(y, k) for y in (2024, 2025) for k in (1, 2, 3, 4)]
QUARTER_INVEST = [_quarter(y, k) for y in range(2020, 2026) for k in (1, 2, 3, 4)]

# --- Clients et contrats ---------------------------------------------------
CONTRACT = [
    V("sans engagement", q("Month-to-month"), {"nom": "sans engagement"}),
    V("d'un an", q("One year"), {"nom": "avec un engagement d'un an"}),
    V("de deux ans", q("Two year"), {"nom": "avec un engagement de deux ans"}),
]
PAYMENT = [
    V("par chèque électronique", q("Electronic check")),
    V("par chèque postal", q("Mailed check")),
    V("par prélèvement bancaire automatique", q("Bank transfer (automatic)")),
    V("par carte bancaire automatique", q("Credit card (automatic)")),
]
INTERNET = [
    V("en DSL", q("DSL"), {"nom": "DSL"}),
    V("en fibre optique", q("Fiber optic"), {"nom": "fibre optique"}),
]
OPTION = [
    V("la sécurité en ligne", "online_security"),
    V("la sauvegarde en ligne", "online_backup"),
    V("la protection de l'appareil", "device_protection"),
    V("l'assistance technique", "tech_support"),
    V("le streaming TV", "streaming_tv"),
    V("le streaming de films", "streaming_movies"),
]
GENDER = [V("femmes", q("Female"), {"sexe": "féminin", "groupe": "clientes"}),
          V("hommes", q("Male"), {"sexe": "masculin", "groupe": "clients hommes"})]

# --- Catalogue -------------------------------------------------------------
PLAN = [V(n, q(n)) for n in (
    "Mobile Essentiel 4G", "Mobile Plus 4G", "Mobile Pro 4G", "Mobile Max 5G", "Mobile Illimité 5G",
    "Box DSL Start", "Box DSL Confort", "Fibre 100 Mbps", "Fibre 500 Mbps", "Fibre 1 Gbps")]
PLAN_TYPE = [V("mobiles", q("mobile"), {"un": "mobile"}), V("Internet fixe", q("broadband"), {"un": "Internet fixe"})]
PLAN_TECH = [V(t, q(s)) for t, s in (("4G", "4G"), ("5G", "5G"), ("DSL", "DSL"), ("fibre optique", "Fiber optic"))]

# --- Support ---------------------------------------------------------------
TICKET_CAT = [
    V("de facturation", q("billing")), V("liés au réseau", q("network")),
    V("techniques", q("technical")), V("commerciaux", q("commercial")),
    V("de demande de résiliation", q("cancellation")),
]
CHANNEL = [
    V("par le centre d'appels", q("call_center")), V("en boutique", q("shop")),
    V("via l'application mobile", q("mobile_app")), V("via le site web", q("web")),
]
PRIORITY = [V("basse", q("low")), V("moyenne", q("medium")), V("haute", q("high"))]

# --- Réseau ----------------------------------------------------------------
SITE_TECH = [V(t, q(t)) for t in ("2G", "3G", "4G", "5G")]
INV_TECH = [V("la 3G", q("3G")), V("la 4G", q("4G")), V("la 5G", q("5G")), V("la fibre optique", q("Fiber optic"))]
INV_CAT = [
    V("en nouveaux sites", q("new_sites")), V("de modernisation", q("upgrade")),
    V("dans le réseau de transport (backbone)", q("backbone")), V("de maintenance", q("maintenance")),
]
CAUSE = [
    V("une coupure d'électricité", q("power_outage")), V("une coupure de fibre", q("fiber_cut")),
    V("une panne d'équipement", q("equipment_failure")), V("les intempéries", q("weather")),
    V("le vandalisme", q("vandalism")),
]
SEVERITY = [V("mineurs", q("minor")), V("majeurs", q("major")), V("critiques", q("critical"))]
SITE_STATUS = [V("en service", q("active")), V("en maintenance", q("maintenance")), V("hors service", q("decommissioned"))]
INV_AMOUNT = [V("500 000", "500000"), V("1 million de", "1000000"), V("2 millions de", "2000000")]


# --- Segments et règles métier (valeurs des vues kpi.*) --------------------
TENURE_BAND = [V("nouveaux clients", q("new")), V("clients confirmés", q("established")), V("clients fidèles", q("loyal"))]
VALUE_SEGMENT = [V("faible valeur", q("low")), V("valeur moyenne", q("medium")), V("forte valeur", q("high"))]
RULE_DOMAIN = [
    V("le churn", q("churn")), V("le chiffre d'affaires et l'ARPU", q("revenue")), V("la facturation", q("billing")),
    V("la segmentation des clients", q("segmentation")), V("le support client", q("support")),
    V("le réseau", q("network")), V("l'état des clients", q("customers")),
]
RULE_ITEM = [
    V("le délai de dormance d'un client", q("customers.dormancy_days")),
    V("la tolérance de paiement avant qu'une facture soit en retard", q("billing.late_grace_days")),
    V("le seuil d'ancienneté d'un client fidèle", q("segmentation.tenure_loyal_min_months")),
    V("le seuil de facture mensuelle d'un client à forte valeur", q("segmentation.value_high_min_usd")),
    V("le délai maximal de résolution d'un ticket prioritaire", q("support.sla_high_hours")),
    V("la durée à partir de laquelle un incident est long", q("network.long_incident_hours")),
    V("la note minimale d'un client satisfait", q("support.csat_min_score")),
    V("le taux de taxes inclus dans les factures", q("revenue.tax_rate_pct")),
]

# --- Valeurs numériques ----------------------------------------------------
def nums(*values) -> list[V]:
    return [V(str(v).replace(".", ","), str(v)) for v in values]


TOP_N = nums(3, 5, 10)
TOP_N_REG = nums(2, 3, 5)  # classements de provinces (il n'y en a que 10)
TENURE = nums(6, 12, 24, 36, 48, 60)
CHARGE = nums(30, 50, 70, 90, 100)
DATA_GB = nums(5, 10, 50, 100, 200, 300)
PRICE = nums(10, 20, 30, 50)
N_TICKETS = nums(1, 2, 3)
N_TICKETS_HIGH = nums(2, 3, 4)
N_SUBS = nums(50, 100, 200, 500)
SMS = nums(30, 50, 80, 120)
N_INCIDENTS = nums(5, 8, 10)
PCT_DROP = nums(20, 30, 50)
PARETO = nums(20, 50, 80)
HEAVY_PCT = nums(20, 25, 30)
MONTHS_K = nums(3, 4, 5)
N_CONVERGENT = nums(5, 10, 20)
N_SUBS_PLAN = nums(600, 1000, 1500, 2000)
INV_CUMUL = [V("10 millions de", "10000000"), V("5 millions de", "5000000"), V("20 millions de", "20000000")]

DOMAINS = {name: value for name, value in globals().items() if name.isupper() and isinstance(value, list)}
