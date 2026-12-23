"""Gabarits question (français) / SQL (PostgreSQL) adaptés à la base télécom.

Chaque gabarit :
- tid       : identifiant stable (sert au découpage train/dev/test par gabarit)
- seeds     : graines d'inspiration (G = gretelai/synthetic_text_to_sql, O = autres datasets)
- theme     : domaine métier
- questions : formulations françaises (paraphrases) ; {slot} ou {slot.attribut}
- sql       : requête de référence ; {slot.sql} ou {slot.attribut}
- slots     : nom du slot -> nom du domaine (voir slots.py)

Règles métier : aucune définition variable d'un opérateur à l'autre n'est écrite dans le SQL.
Les notions « client actif / dormant / perdu », taux de churn, chiffre d'affaires, ARPU,
retard et impayé, segments, SLA, satisfaction et incident long passent par les vues kpi.*,
qui appliquent les valeurs de rules.business_rules (voir telecom_db/business_rules.sql).
Les seuils écrits dans une question (« plus de 100 dollars », « plus de 24 heures ») restent
des littéraux : ils viennent de la question, pas d'une définition métier.
"""

T = []


def t(tid, seeds, theme, questions, sql, slots=None):
    T.append({"tid": tid, "seeds": seeds, "theme": theme, "questions": questions,
              "sql": " ".join(sql.split()), "slots": slots or {}})


CHURN_BASE = ("c.signup_date <= {y.end} AND (c.lost_date IS NULL OR c.lost_date >= {y.start})")

# =============================================================================
# A. Clients et churn
# =============================================================================
t("T001", ["G043", "G099"], "clients",
  ["Combien de clients actifs avons-nous {region.dans} ?",
   "Quel est le nombre de clients actifs {region.dans} ?",
   "Donne-moi le nombre de clients encore actifs {region.dans}."],
  """SELECT count(*) AS nb_clients_actifs FROM kpi.v_customers c JOIN ref.regions r ON r.region_id = c.region_id
     WHERE c.is_active AND r.region_name = {region.sql}""",
  {"region": "REGION"})

t("T002", ["G043", "G047"], "clients",
  ["Quel est le nombre de clients actifs par province, du plus grand au plus petit ?",
   "Classe les provinces selon leur nombre de clients actifs.",
   "Combien de clients actifs compte chaque province ?"],
  """SELECT r.region_name, count(*) AS nb_clients_actifs FROM kpi.v_customers c JOIN ref.regions r ON r.region_id = c.region_id
     WHERE c.is_active GROUP BY r.region_name ORDER BY nb_clients_actifs DESC, r.region_name""")

t("T003", ["G077"], "churn",
  ["Quel est le taux de churn global de la base clients ?",
   "Quel pourcentage de nos clients avons-nous perdus ?",
   "Donne le taux de perte de clients global, en pourcentage."],
  """SELECT round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct FROM kpi.v_customers c""")

t("T004", ["G077", "G093"], "churn",
  ["Quel est le taux de churn par type de contrat ?",
   "Compare le taux de perte de clients selon le type d'engagement du contrat.",
   "Pour chaque type de contrat, quel pourcentage de clients a été perdu ?"],
  """SELECT ct.contract_type, round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct
     FROM kpi.v_customers c JOIN crm.contracts ct ON ct.customer_id = c.customer_id
     GROUP BY ct.contract_type ORDER BY taux_churn_pct DESC""")

t("T005", ["G077"], "churn",
  ["Quel est le taux de churn des clients ayant un contrat {contract} ?",
   "Quel pourcentage des clients avec un contrat {contract} a été perdu ?"],
  """SELECT round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct
     FROM kpi.v_customers c JOIN crm.contracts ct ON ct.customer_id = c.customer_id WHERE ct.contract_type = {contract.sql}""",
  {"contract": "CONTRACT"})

t("T006", ["G003"], "churn",
  ["Combien de clients avons-nous perdus en {y} ?",
   "Quel est le nombre de clients perdus au cours de l'année {y} ?",
   "Nombre de départs de clients enregistrés en {y} ?"],
  """SELECT count(*) AS nb_clients_perdus FROM kpi.v_lost_customers l
     WHERE l.lost_date >= {y.start} AND l.lost_date < {y.next}""",
  {"y": "YEAR_ACTIVITY"})

t("T007", ["G003", "G022"], "churn",
  ["Combien de clients avons-nous perdus {region.dans} en {y} ?",
   "Quel est le nombre de clients perdus {region.dans} sur l'année {y} ?"],
  """SELECT count(*) AS nb_clients_perdus FROM kpi.v_customers c JOIN ref.regions r ON r.region_id = c.region_id
     WHERE r.region_name = {region.sql} AND c.lost_date >= {y.start} AND c.lost_date < {y.next}""",
  {"region": "REGION", "y": "YEAR_ACTIVITY"})

t("T008", ["G077", "G078"], "churn",
  ["Quel est le taux de churn en {y} ?",
   "Quel a été le taux de perte de clients sur l'année {y} ?",
   "Calcule le taux de churn annuel {y} en pourcentage."],
  """SELECT cr.churn_rate_pct AS taux_churn_pct FROM kpi.v_churn_rate_yearly cr WHERE cr.period_year = {y}""",
  {"y": "YEAR_ACTIVITY"})

t("T009", ["G078", "G047"], "churn",
  ["Quel est le taux de churn par province en {y} ?",
   "Donne le taux de perte de clients de chaque province pour l'année {y}, du plus élevé au plus faible."],
  """SELECT r.region_name, round(100.0 * count(*) FILTER (WHERE b.is_lost_in_period) / count(*), 2) AS taux_churn_pct
     FROM kpi.v_churn_base b JOIN ref.regions r ON r.region_id = b.region_id WHERE b.period_year = {y}
     GROUP BY r.region_name ORDER BY taux_churn_pct DESC, r.region_name""",
  {"y": "YEAR_ACTIVITY"})

t("T010", ["G039", "G049"], "churn",
  ["Combien de clients avons-nous perdus chaque mois en {y} ?",
   "Donne l'évolution mensuelle du nombre de clients perdus en {y}."],
  """SELECT date_trunc('month', l.lost_date)::date AS mois, count(*) AS nb_clients_perdus FROM kpi.v_lost_customers l
     WHERE l.lost_date >= {y.start} AND l.lost_date < {y.next} GROUP BY mois ORDER BY mois""",
  {"y": "YEAR_ACTIVITY"})

t("T011", ["G083", "G069"], "churn",
  ["Quel est le taux de churn selon le type d'accès Internet ?",
   "Compare le taux de résiliation des clients DSL, fibre optique et sans Internet."],
  """SELECT cs.internet_service, round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct
     FROM kpi.v_customers c JOIN crm.customer_services cs ON cs.customer_id = c.customer_id
     GROUP BY cs.internet_service ORDER BY taux_churn_pct DESC""")

t("T012", ["G077"], "churn",
  ["Quel est le taux de churn selon le mode de paiement ?",
   "Pour chaque mode de paiement, quel pourcentage de clients a été perdu ?"],
  """SELECT ct.payment_method, round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct
     FROM kpi.v_customers c JOIN crm.contracts ct ON ct.customer_id = c.customer_id
     GROUP BY ct.payment_method ORDER BY taux_churn_pct DESC""")

t("T013", ["G069"], "churn",
  ["Perdons-nous plus de clients seniors que d'autres ? Donne le taux de churn des seniors et des non-seniors.",
   "Compare le taux de churn des clients de 65 ans et plus avec celui des autres clients."],
  """SELECT c.senior_citizen, round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct
     FROM kpi.v_customers c GROUP BY c.senior_citizen ORDER BY c.senior_citizen""")

t("T014", ["G064"], "churn",
  ["Quelle est l'ancienneté moyenne, en mois, des clients selon leur état (actif, dormant ou perdu) ?",
   "Compare l'ancienneté moyenne des clients actifs, dormants et perdus."],
  """SELECT c.customer_state, round(avg(c.tenure_months), 1) AS anciennete_moyenne_mois FROM kpi.v_customers c
     GROUP BY c.customer_state ORDER BY c.customer_state""")

t("T015", ["G064", "G077"], "clients",
  ["Combien de clients actifs {region.dans} ont plus de {n} mois d'ancienneté ?",
   "Nombre de clients actifs {region.dans} présents depuis plus de {n} mois ?"],
  """SELECT count(*) AS nb_clients FROM kpi.v_customers c JOIN ref.regions r ON r.region_id = c.region_id
     WHERE c.is_active AND r.region_name = {region.sql} AND c.tenure_months > {n.sql}""",
  {"region": "REGION", "n": "TENURE"})

t("T016", ["G003", "G055"], "clients",
  ["Combien de nouveaux clients avons-nous gagnés en {m} ?",
   "Combien de clients se sont inscrits en {m} ?"],
  """SELECT count(*) AS nb_nouveaux_clients FROM kpi.v_customers c
     WHERE c.signup_date >= {m.sql} AND c.signup_date < {m.next}""",
  {"m": "MONTH"})

t("T017", ["G055"], "clients",
  ["Combien de nouveaux clients avons-nous gagnés chaque année {region.dans} ?",
   "Donne le nombre d'inscriptions par année {region.dans}."],
  """SELECT extract(year FROM c.signup_date)::int AS annee, count(*) AS nb_nouveaux_clients
     FROM kpi.v_customers c JOIN ref.regions r ON r.region_id = c.region_id WHERE r.region_name = {region.sql}
     GROUP BY annee ORDER BY annee""",
  {"region": "REGION"})

t("T018", ["G010", "O009"], "clients",
  ["Quels sont les {n} clients actifs {region.dans} qui ont la facture mensuelle la plus élevée ?",
   "Liste les {n} clients actifs {region.dans} avec les montants mensuels les plus élevés."],
  """SELECT c.customer_id, ct.monthly_charges FROM kpi.v_customers c JOIN crm.contracts ct ON ct.customer_id = c.customer_id
     JOIN ref.regions r ON r.region_id = c.region_id WHERE c.is_active AND r.region_name = {region.sql}
     ORDER BY ct.monthly_charges DESC, c.customer_id LIMIT {n.sql}""",
  {"region": "REGION", "n": "TOP_N"})

t("T019", ["G017"], "facturation",
  ["Quel est le montant mensuel maximum payé par un client ayant un contrat {contract} ?",
   "Quelle est la facture mensuelle la plus élevée parmi les contrats {contract} ?"],
  """SELECT max(ct.monthly_charges) AS montant_mensuel_max FROM crm.contracts ct WHERE ct.contract_type = {contract.sql}""",
  {"contract": "CONTRACT"})

t("T020", ["G016", "G008"], "facturation",
  ["Quel est le montant mensuel moyen facturé par type de contrat ?",
   "Donne la facture mensuelle moyenne pour chaque type de contrat."],
  """SELECT ct.contract_type, round(avg(ct.monthly_charges), 2) AS montant_mensuel_moyen FROM crm.contracts ct
     GROUP BY ct.contract_type ORDER BY montant_mensuel_moyen DESC""")

t("T021", ["G008", "G051"], "facturation",
  ["Quel est le montant mensuel moyen des clients actifs selon leur accès Internet ?",
   "Compare la facture mensuelle moyenne des clients actifs DSL, fibre et sans Internet."],
  """SELECT cs.internet_service, round(avg(ct.monthly_charges), 2) AS montant_mensuel_moyen
     FROM kpi.v_customers c JOIN crm.contracts ct ON ct.customer_id = c.customer_id
     JOIN crm.customer_services cs ON cs.customer_id = c.customer_id WHERE c.is_active
     GROUP BY cs.internet_service ORDER BY montant_mensuel_moyen DESC""")

t("T022", ["G004", "G020"], "services",
  ["Combien de clients actifs {internet} n'ont pas souscrit {option} ?",
   "Nombre de clients actifs Internet {internet} sans {option} ?"],
  """SELECT count(*) AS nb_clients FROM kpi.v_customers c JOIN crm.customer_services cs ON cs.customer_id = c.customer_id
     WHERE c.is_active AND cs.internet_service = {internet.sql} AND cs.{option.sql} = false""",
  {"internet": "INTERNET", "option": "OPTION"})

t("T023", ["G085", "G036"], "services",
  ["Sur toute la base, quel pourcentage des clients ayant Internet a souscrit {option} ?",
   "Parmi tous les clients (actifs et résiliés) disposant d'un accès Internet, quelle part a pris {option} ?"],
  """SELECT round(100.0 * count(*) FILTER (WHERE cs.{option.sql}) / count(*), 2) AS part_pct
     FROM crm.customer_services cs WHERE cs.internet_service <> 'None'""",
  {"option": "OPTION"})

t("T024", ["G083"], "services",
  ["Sur toute la base clients (actifs et résiliés), quelle est la répartition par type d'accès Internet, en nombre et en pourcentage ?",
   "Montre le pourcentage de clients de toute la base pour chaque type d'accès Internet, du plus fréquent au moins fréquent."],
  """SELECT cs.internet_service, count(*) AS nb_clients, round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS part_pct
     FROM crm.customer_services cs GROUP BY cs.internet_service ORDER BY nb_clients DESC""")

t("T025", ["G069", "G047"], "clients",
  ["Combien de clients seniors actifs y a-t-il dans chaque province ?",
   "Donne le nombre de clients actifs de 65 ans et plus par province."],
  """SELECT r.region_name, count(*) AS nb_seniors FROM kpi.v_customers c JOIN ref.regions r ON r.region_id = c.region_id
     WHERE c.is_active AND c.senior_citizen GROUP BY r.region_name ORDER BY nb_seniors DESC, r.region_name""")

t("T026", ["G069"], "churn",
  ["Quel est le taux de churn des clients qui ont un conjoint et des personnes à charge ?",
   "Parmi les clients avec partenaire et personnes à charge, quel pourcentage a été perdu ?"],
  """SELECT round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct
     FROM kpi.v_customers c WHERE c.has_partner AND c.has_dependents""")

t("T027", ["G019", "G070"], "facturation",
  ["Quels clients n'ont encore aucun montant total facturé ?",
   "Liste les clients dont le total facturé n'est pas encore renseigné."],
  """SELECT ct.customer_id FROM crm.contracts ct WHERE ct.total_charges IS NULL ORDER BY ct.customer_id""")

t("T028", ["G016"], "churn",
  ["Quel est le montant total moyen facturé aux clients perdus, par type de contrat ?",
   "Pour les clients perdus, quel était en moyenne leur total facturé selon le type de contrat ?"],
  """SELECT ct.contract_type, round(avg(ct.total_charges), 2) AS total_facture_moyen
     FROM kpi.v_customers c JOIN crm.contracts ct ON ct.customer_id = c.customer_id WHERE c.is_lost
     GROUP BY ct.contract_type ORDER BY ct.contract_type""")

t("T029", ["G069"], "churn",
  ["Quel est le taux de churn des clients de sexe {g.sexe} ?",
   "Quel pourcentage des {g.groupe} avons-nous perdu ?"],
  """SELECT round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct
     FROM kpi.v_customers c WHERE c.gender = {g.sql}""",
  {"g": "GENDER"})

t("T030", ["G005", "O023"], "services",
  ["Combien de clients actifs {region.dans} ont à la fois plusieurs lignes et {option} ?",
   "Nombre de clients actifs {region.dans} avec plusieurs lignes téléphoniques et {option} ?"],
  """SELECT count(*) AS nb_clients FROM kpi.v_customers c JOIN crm.customer_services cs ON cs.customer_id = c.customer_id
     JOIN ref.regions r ON r.region_id = c.region_id
     WHERE c.is_active AND r.region_name = {region.sql} AND cs.multiple_lines AND cs.{option.sql}""",
  {"region": "REGION", "option": "OPTION"})

# =============================================================================
# B. Forfaits et abonnements
# =============================================================================
t("T031", ["G090", "G093"], "forfaits",
  ["Quels sont les {n} forfaits qui comptent le plus d'abonnements actifs ?",
   "Donne le top {n} des forfaits par nombre d'abonnements actifs."],
  """SELECT p.plan_name, count(*) AS nb_abonnements FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
     WHERE s.status = 'active' GROUP BY p.plan_name ORDER BY nb_abonnements DESC, p.plan_name LIMIT {n.sql}""",
  {"n": "TOP_N"})

t("T032", ["G001", "G023", "G099"], "forfaits",
  ["Combien de lignes mobiles actives y a-t-il {region.dans} ?",
   "Quel est le nombre de lignes mobiles actives {region.dans} ?"],
  """SELECT count(*) AS nb_lignes_mobiles FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
     JOIN kpi.v_customers c ON c.customer_id = s.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE s.status = 'active' AND p.plan_type = 'mobile' AND r.region_name = {region.sql}""",
  {"region": "REGION"})

t("T033", ["G023"], "forfaits",
  ["Combien d'abonnements actifs aux forfaits {pt} ont un volume de data limité ?",
   "Nombre d'abonnements {pt} actifs dont le forfait n'est pas illimité ?"],
  """SELECT count(*) AS nb_abonnements FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
     WHERE s.status = 'active' AND p.plan_type = {pt.sql} AND p.data_allowance_gb IS NOT NULL""",
  {"pt": "PLAN_TYPE"})

t("T034", ["G004", "G026", "O029"], "forfaits",
  ["Quels forfaits {pt} coûtent plus de {price} dollars par mois ?",
   "Liste les forfaits {pt} dont le prix mensuel dépasse {price} USD."],
  """SELECT p.plan_name, p.monthly_price_usd FROM catalog.plans p WHERE p.plan_type = {pt.sql} AND p.monthly_price_usd > {price.sql}
     ORDER BY p.monthly_price_usd, p.plan_name""",
  {"pt": "PLAN_TYPE", "price": "PRICE"})

t("T035", ["G051", "G008"], "forfaits",
  ["Quel est le prix mensuel moyen des forfaits par technologie, du plus cher au moins cher ?",
   "Classe les technologies selon le prix moyen de leurs forfaits."],
  """SELECT p.technology, round(avg(p.monthly_price_usd), 2) AS prix_moyen_usd FROM catalog.plans p
     GROUP BY p.technology ORDER BY prix_moyen_usd DESC""")

t("T036", ["G085"], "forfaits",
  ["Quel pourcentage des lignes mobiles actives est sur un forfait 5G, par province ?",
   "Pour chaque province, quelle part des lignes mobiles actives utilise un forfait 5G ?"],
  """SELECT r.region_name, round(100.0 * count(*) FILTER (WHERE p.technology = '5G') / count(*), 2) AS part_5g_pct
     FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
     JOIN kpi.v_customers c ON c.customer_id = s.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE s.status = 'active' AND p.plan_type = 'mobile' GROUP BY r.region_name ORDER BY part_5g_pct DESC, r.region_name""")

t("T037", ["G057", "G093"], "forfaits",
  ["Combien d'abonnements actifs au forfait « {plan} » y a-t-il {region.dans} ?",
   "Nombre d'abonnés actifs au forfait {plan} {region.dans} ?"],
  """SELECT count(*) AS nb_abonnements FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
     JOIN kpi.v_customers c ON c.customer_id = s.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE s.status = 'active' AND p.plan_name = {plan.sql} AND r.region_name = {region.sql}""",
  {"plan": "PLAN", "region": "REGION"})

t("T038", ["G096", "G098", "O023"], "forfaits",
  ["Combien de clients actifs ont à la fois une ligne mobile et un accès Internet fixe ?",
   "Nombre de clients actifs abonnés à la fois au mobile et à l'Internet fixe ?"],
  """SELECT count(*) AS nb_clients FROM (
       SELECT s.customer_id FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
       WHERE s.status = 'active' AND p.plan_type = 'mobile'
       INTERSECT
       SELECT s.customer_id FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
       WHERE s.status = 'active' AND p.plan_type = 'broadband') AS x""")

t("T039", ["G099", "G100", "G094"], "forfaits",
  ["Affiche le nombre d'abonnements mobiles actifs et le nombre d'accès Internet fixe actifs {region.dans}.",
   "Combien d'abonnements actifs mobiles et Internet fixe compte-t-on {region.dans} ?"],
  """SELECT p.plan_type, count(*) AS nb_abonnements FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
     JOIN kpi.v_customers c ON c.customer_id = s.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE s.status = 'active' AND r.region_name = {region.sql} GROUP BY p.plan_type ORDER BY p.plan_type""",
  {"region": "REGION"})

t("T040", ["G011", "O029"], "forfaits",
  ["Quels forfaits ont été lancés à partir de {y} ?",
   "Liste les forfaits lancés depuis l'année {y}, avec leur date de lancement."],
  """SELECT p.plan_name, p.launch_date FROM catalog.plans p WHERE p.launch_date >= {y.start} ORDER BY p.launch_date, p.plan_name""",
  {"y": "YEAR_SIGNUP"})

t("T041", ["G092"], "forfaits",
  ["Pour chaque type de forfait, combien de clients actifs distincts sont abonnés et quelle part du total cela représente ?",
   "Nombre de clients actifs distincts par type de forfait, avec leur pourcentage."],
  """SELECT p.plan_type, count(DISTINCT s.customer_id) AS nb_clients,
       round(100.0 * count(DISTINCT s.customer_id) / (SELECT count(*) FROM kpi.v_customers WHERE is_active), 2) AS part_pct
     FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id WHERE s.status = 'active'
     GROUP BY p.plan_type ORDER BY p.plan_type""")

t("T042", ["G001", "G085"], "forfaits",
  ["Combien de lignes sur un forfait 5G ont été ouvertes en {y} ?",
   "Nombre d'abonnements 5G souscrits au cours de l'année {y} ?"],
  """SELECT count(*) AS nb_abonnements_5g FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
     WHERE p.technology = '5G' AND s.start_date >= {y.start} AND s.start_date < {y.next}""",
  {"y": "YEAR_ACTIVITY"})

# =============================================================================
# C. Usage
# =============================================================================
t("T043", ["G009", "G025"], "usage",
  ["Quelle est la consommation data totale, en Go, en {m} ?",
   "Combien de Go de data ont été consommés au total en {m} ?"],
  """SELECT round(sum(u.data_gb), 2) AS data_totale_go FROM usage.monthly_usage u WHERE u.usage_month = {m.sql}""",
  {"m": "MONTH"})

t("T044", ["G015", "G027", "G021"], "usage",
  ["Quelle est la consommation data mensuelle moyenne par client {region.dans} en {y} ?",
   "En {y}, combien de Go un client {region.de} consomme-t-il en moyenne par mois ?"],
  """SELECT round(avg(u.data_gb), 2) AS data_moyenne_go FROM usage.monthly_usage u
     JOIN kpi.v_customers c ON c.customer_id = u.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE r.region_name = {region.sql} AND u.usage_month >= {y.start} AND u.usage_month < {y.next}""",
  {"region": "REGION", "y": "YEAR_ACTIVITY"})

t("T045", ["G061", "G068"], "usage",
  ["Quelle est la plus forte consommation data mensuelle d'un client {region.dans} en {y} ?",
   "Quel est le maximum de data consommée en un mois par un client {region.de} en {y} ?"],
  """SELECT max(u.data_gb) AS data_max_go FROM usage.monthly_usage u
     JOIN kpi.v_customers c ON c.customer_id = u.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE r.region_name = {region.sql} AND u.usage_month >= {y.start} AND u.usage_month < {y.next}""",
  {"region": "REGION", "y": "YEAR_ACTIVITY"})

t("T046", ["G002"], "usage",
  ["Quelle est la plus faible consommation data parmi les clients sans Internet fixe {region.dans} en {m} ?",
   "En {m}, quel est le minimum de data consommée par un client sans accès Internet fixe {region.dans} ?"],
  """SELECT min(u.data_gb) AS data_min_go FROM usage.monthly_usage u
     JOIN kpi.v_customers c ON c.customer_id = u.customer_id JOIN crm.customer_services cs ON cs.customer_id = c.customer_id
     JOIN ref.regions r ON r.region_id = c.region_id
     WHERE cs.internet_service = 'None' AND r.region_name = {region.sql} AND u.usage_month = {m.sql}""",
  {"region": "REGION", "m": "MONTH"})

t("T047", ["G006"], "usage",
  ["Combien de clients n'ont passé aucune minute d'appel en {m} ?",
   "Nombre de clients sans aucun appel en {m} ?"],
  """SELECT count(*) AS nb_clients FROM usage.monthly_usage u WHERE u.usage_month = {m.sql} AND u.voice_minutes = 0""",
  {"m": "MONTH"})

t("T048", ["G026", "O025"], "usage",
  ["Combien de clients ont consommé plus de {gb} Go de data en {m} ?",
   "Nombre de clients ayant dépassé {gb} Go de data en {m} ?"],
  """SELECT count(*) AS nb_clients FROM usage.monthly_usage u WHERE u.usage_month = {m.sql} AND u.data_gb > {gb.sql}""",
  {"gb": "DATA_GB", "m": "MONTH"})

t("T049", ["G046", "G072"], "usage",
  ["Quelles sont les {n} provinces qui ont consommé le plus de data en {y} ?",
   "Top {n} des provinces par volume de data consommé en {y}."],
  """SELECT r.region_name, round(sum(u.data_gb), 2) AS data_totale_go FROM usage.monthly_usage u
     JOIN kpi.v_customers c ON c.customer_id = u.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE u.usage_month >= {y.start} AND u.usage_month < {y.next}
     GROUP BY r.region_name ORDER BY data_totale_go DESC LIMIT {n.sql}""",
  {"n": "TOP_N_REG", "y": "YEAR_ACTIVITY"})

t("T050", ["G084", "G087"], "usage",
  ["Donne la consommation data totale de chaque mois de {y} et son évolution en pourcentage par rapport au mois précédent.",
   "Pour chaque mois de {y}, quel est le volume de data total et la variation par rapport au mois d'avant ?"],
  """SELECT mois, data_totale_go,
       round(100.0 * (data_totale_go - lag(data_totale_go) OVER (ORDER BY mois)) / lag(data_totale_go) OVER (ORDER BY mois), 2) AS variation_pct
     FROM (SELECT u.usage_month AS mois, sum(u.data_gb) AS data_totale_go FROM usage.monthly_usage u
           WHERE u.usage_month >= {y.start} AND u.usage_month < {y.next} GROUP BY u.usage_month) AS m
     ORDER BY mois""",
  {"y": "YEAR_ACTIVITY"})

t("T051", ["G074", "G081", "O009"], "usage",
  ["Quels sont les {n} clients qui ont consommé le plus de data en {y} ?",
   "Liste les {n} plus gros consommateurs de data de l'année {y}, avec leur volume total."],
  """SELECT u.customer_id, round(sum(u.data_gb), 2) AS data_totale_go FROM usage.monthly_usage u
     WHERE u.usage_month >= {y.start} AND u.usage_month < {y.next}
     GROUP BY u.customer_id ORDER BY data_totale_go DESC, u.customer_id LIMIT {n.sql}""",
  {"n": "TOP_N", "y": "YEAR_ACTIVITY"})

t("T052", ["G035", "G053"], "usage",
  ["Quelle est la consommation data mensuelle moyenne selon le type d'accès Internet en {y} ?",
   "En {y}, compare la consommation data moyenne par mois des clients DSL, fibre et sans Internet."],
  """SELECT cs.internet_service, round(avg(u.data_gb), 2) AS data_moyenne_go FROM usage.monthly_usage u
     JOIN crm.customer_services cs ON cs.customer_id = u.customer_id
     WHERE u.usage_month >= {y.start} AND u.usage_month < {y.next} GROUP BY cs.internet_service ORDER BY data_moyenne_go DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T053", ["G069"], "usage",
  ["Les clients avec {option} consomment-ils plus de data ? Compare leur consommation mensuelle moyenne avec celle des autres clients Internet.",
   "Consommation data mensuelle moyenne des clients Internet avec et sans {option} ?"],
  """SELECT cs.{option.sql} AS avec_option, round(avg(u.data_gb), 2) AS data_moyenne_go FROM usage.monthly_usage u
     JOIN crm.customer_services cs ON cs.customer_id = u.customer_id WHERE cs.internet_service <> 'None'
     GROUP BY cs.{option.sql} ORDER BY avec_option""",
  {"option": "OPTION"})

t("T054", ["G060", "O017"], "usage",
  ["Combien de clients ont utilisé de la data en itinérance en {y} ?",
   "Nombre de clients ayant consommé de la data en roaming au cours de {y} ?"],
  """SELECT count(DISTINCT u.customer_id) AS nb_clients FROM usage.monthly_usage u
     WHERE u.usage_month >= {y.start} AND u.usage_month < {y.next} AND u.roaming_data_gb > 0""",
  {"y": "YEAR_ACTIVITY"})

t("T055", ["G060"], "usage",
  ["Quel est le volume total de data en itinérance par province en {y} ?",
   "Donne la data consommée en roaming par province pour {y}, de la plus forte à la plus faible."],
  """SELECT r.region_name, round(sum(u.roaming_data_gb), 2) AS roaming_total_go FROM usage.monthly_usage u
     JOIN kpi.v_customers c ON c.customer_id = u.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE u.usage_month >= {y.start} AND u.usage_month < {y.next}
     GROUP BY r.region_name ORDER BY roaming_total_go DESC, r.region_name""",
  {"y": "YEAR_ACTIVITY"})

t("T056", ["G056"], "usage",
  ["Quel est le nombre moyen de minutes d'appel par mois selon le type de contrat, pour les clients ayant la téléphonie ?",
   "Compare le temps d'appel mensuel moyen des clients téléphonie selon leur type de contrat."],
  """SELECT ct.contract_type, round(avg(u.voice_minutes), 1) AS minutes_moyennes FROM usage.monthly_usage u
     JOIN crm.contracts ct ON ct.customer_id = u.customer_id JOIN crm.customer_services cs ON cs.customer_id = u.customer_id
     WHERE cs.phone_service GROUP BY ct.contract_type ORDER BY minutes_moyennes DESC""")

t("T057", ["G087"], "usage",
  ["Quels sont les {n} clients dont la consommation data a le plus augmenté entre janvier et décembre {y} ?",
   "Identifie les {n} clients avec la plus forte hausse de data entre le premier et le dernier mois de {y}."],
  """SELECT customer_id, data_janvier_go, data_decembre_go, data_decembre_go - data_janvier_go AS hausse_go FROM (
       SELECT u.customer_id,
         max(u.data_gb) FILTER (WHERE extract(month FROM u.usage_month) = 1) AS data_janvier_go,
         max(u.data_gb) FILTER (WHERE extract(month FROM u.usage_month) = 12) AS data_decembre_go
       FROM usage.monthly_usage u WHERE u.usage_month >= {y.start} AND u.usage_month < {y.next}
       GROUP BY u.customer_id) AS x
     WHERE data_janvier_go IS NOT NULL AND data_decembre_go IS NOT NULL
     ORDER BY hausse_go DESC, customer_id LIMIT {n.sql}""",
  {"n": "TOP_N", "y": "YEAR_ACTIVITY"})

t("T058", ["G088"], "usage",
  ["Quelle est la consommation data mensuelle moyenne des 10 % de clients qui consomment le plus en {y} ?",
   "En {y}, combien de Go par mois consomment en moyenne les 10 % de plus gros consommateurs ?"],
  """WITH conso AS (SELECT u.customer_id, avg(u.data_gb) AS data_moyenne FROM usage.monthly_usage u
       WHERE u.usage_month >= {y.start} AND u.usage_month < {y.next} GROUP BY u.customer_id),
     deciles AS (SELECT customer_id, data_moyenne, ntile(10) OVER (ORDER BY data_moyenne DESC) AS decile FROM conso)
     SELECT round(avg(data_moyenne), 2) AS data_moyenne_go FROM deciles WHERE decile = 1""",
  {"y": "YEAR_ACTIVITY"})

t("T059", ["G079", "G076", "O012"], "usage",
  ["Combien de clients {region.de} ont, en {m}, consommé plus de data que la moyenne de leur province ?",
   "En {m}, combien de clients {region.de} dépassent la consommation data moyenne de la province ?"],
  """WITH conso AS (SELECT u.customer_id, u.data_gb FROM usage.monthly_usage u JOIN kpi.v_customers c ON c.customer_id = u.customer_id
                   JOIN ref.regions r ON r.region_id = c.region_id WHERE r.region_name = {region.sql} AND u.usage_month = {m.sql})
     SELECT count(*) AS nb_clients FROM conso WHERE data_gb > (SELECT avg(data_gb) FROM conso)""",
  {"region": "REGION", "m": "MONTH"})

t("T060", ["G069"], "usage",
  ["Quelle est la consommation data mensuelle moyenne selon l'âge (senior ou non) et le type d'accès Internet ?",
   "Répartis la consommation data moyenne par mois par catégorie d'âge et par type d'accès Internet."],
  """SELECT c.senior_citizen, cs.internet_service, round(avg(u.data_gb), 2) AS data_moyenne_go FROM usage.monthly_usage u
     JOIN kpi.v_customers c ON c.customer_id = u.customer_id JOIN crm.customer_services cs ON cs.customer_id = u.customer_id
     GROUP BY c.senior_citizen, cs.internet_service ORDER BY c.senior_citizen, cs.internet_service""")

t("T061", ["G071", "G072", "O001"], "usage",
  ["Quelles provinces ont une consommation data totale supérieure à la moyenne des provinces en {y} ?",
   "En {y}, liste les provinces dont le volume de data dépasse la moyenne provinciale."],
  """WITH par_region AS (SELECT r.region_name, sum(u.data_gb) AS data_totale_go FROM usage.monthly_usage u
       JOIN kpi.v_customers c ON c.customer_id = u.customer_id JOIN ref.regions r ON r.region_id = c.region_id
       WHERE u.usage_month >= {y.start} AND u.usage_month < {y.next} GROUP BY r.region_name)
     SELECT region_name, round(data_totale_go, 2) AS data_totale_go FROM par_region
     WHERE data_totale_go > (SELECT avg(data_totale_go) FROM par_region) ORDER BY data_totale_go DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T062", ["O003"], "usage",
  ["Quel est le nombre moyen de SMS envoyés par mois par les clients qui envoient plus de {n} SMS par mois en moyenne ?",
   "Parmi les clients dont la moyenne dépasse {n} SMS par mois, quelle est leur moyenne de SMS mensuelle ?"],
  """SELECT round(avg(sms_moyen), 1) AS sms_moyen FROM (SELECT u.customer_id, avg(u.sms_count) AS sms_moyen
       FROM usage.monthly_usage u GROUP BY u.customer_id HAVING avg(u.sms_count) > {n.sql}) AS x""",
  {"n": "SMS"})

# =============================================================================
# D. Facturation et chiffre d'affaires
# =============================================================================
t("T063", ["G018", "G066", "G097"], "facturation",
  ["Quel est le chiffre d'affaires total de {y} ?",
   "Combien de chiffre d'affaires avons-nous réalisé sur l'année {y} ?",
   "Chiffre d'affaires de l'année {y} ?"],
  """SELECT sum(rv.revenue_usd) AS chiffre_affaires_usd FROM kpi.v_customer_monthly_revenue rv
     WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next}""",
  {"y": "YEAR_ACTIVITY"})

t("T064", ["G022", "G065"], "facturation",
  ["Quel est le chiffre d'affaires {region.dans} pour {q} ?",
   "Quel chiffre d'affaires a-t-on réalisé {region.dans} au cours du {q.court} ?"],
  """SELECT sum(rv.revenue_usd) AS chiffre_affaires_usd FROM kpi.v_customer_monthly_revenue rv
     JOIN kpi.v_customers c ON c.customer_id = rv.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE r.region_name = {region.sql} AND rv.revenue_month >= {q.start} AND rv.revenue_month < {q.next}""",
  {"region": "REGION", "q": "QUARTER"})

t("T065", ["G091", "G038"], "facturation",
  ["Quel est le chiffre d'affaires par province en {y}, du plus élevé au plus faible ?",
   "Classe les provinces selon leur chiffre d'affaires {y}."],
  """SELECT r.region_name, sum(rv.revenue_usd) AS chiffre_affaires_usd FROM kpi.v_customer_monthly_revenue rv
     JOIN kpi.v_customers c ON c.customer_id = rv.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next}
     GROUP BY r.region_name ORDER BY chiffre_affaires_usd DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T066", ["G041", "G039"], "facturation",
  ["Quel est le chiffre d'affaires de chaque mois en {y} ?",
   "Donne le chiffre d'affaires mois par mois pour l'année {y}."],
  """SELECT rv.revenue_month AS mois, sum(rv.revenue_usd) AS chiffre_affaires_usd FROM kpi.v_customer_monthly_revenue rv
     WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next} GROUP BY rv.revenue_month ORDER BY mois""",
  {"y": "YEAR_ACTIVITY"})

t("T067", ["G038", "G016"], "facturation",
  ["Quel est le chiffre d'affaires par type de contrat en {y} ?",
   "Répartis le chiffre d'affaires de {y} selon le type de contrat."],
  """SELECT ct.contract_type, sum(rv.revenue_usd) AS chiffre_affaires_usd FROM kpi.v_customer_monthly_revenue rv
     JOIN crm.contracts ct ON ct.customer_id = rv.customer_id
     WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next} GROUP BY ct.contract_type ORDER BY chiffre_affaires_usd DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T068", ["G016", "G041"], "forfaits",
  ["Quel est le revenu mensuel théorique, au prix catalogue, des abonnements actifs pour chaque forfait ?",
   "Pour chaque forfait, combien rapportent par mois les abonnements actifs au prix du catalogue ?"],
  """SELECT p.plan_name, sum(p.monthly_price_usd) AS revenu_mensuel_catalogue_usd FROM crm.subscriptions s
     JOIN catalog.plans p ON p.plan_id = s.plan_id WHERE s.status = 'active'
     GROUP BY p.plan_name ORDER BY revenu_mensuel_catalogue_usd DESC, p.plan_name""")

t("T069", ["G041"], "facturation",
  ["Quel est l'ARPU mensuel moyen en {y} ?",
   "Quel est le revenu moyen par client et par mois (ARPU) sur {y} ?"],
  """SELECT round(sum(rv.revenue_usd) / nullif(count(*) FILTER (WHERE rv.arpu_eligible), 0), 2) AS arpu_usd FROM kpi.v_customer_monthly_revenue rv
     WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next}""",
  {"y": "YEAR_ACTIVITY"})

t("T070", ["G041", "G065"], "facturation",
  ["Quel est l'ARPU mensuel par province en {y} ?",
   "Donne le revenu moyen par client et par mois de chaque province pour {y}."],
  """SELECT r.region_name, round(sum(rv.revenue_usd) / nullif(count(*) FILTER (WHERE rv.arpu_eligible), 0), 2) AS arpu_usd FROM kpi.v_customer_monthly_revenue rv
     JOIN kpi.v_customers c ON c.customer_id = rv.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next} GROUP BY r.region_name ORDER BY arpu_usd DESC, r.region_name""",
  {"y": "YEAR_ACTIVITY"})

t("T071", ["G014", "G019"], "facturation",
  ["Combien de factures sont restées impayées en {y}, et pour quel montant ?",
   "Nombre et montant total des factures impayées de {y} ?"],
  """SELECT count(*) AS nb_factures_impayees, sum(i.amount_usd) AS montant_impaye_usd FROM kpi.v_invoices i
     WHERE i.is_unpaid AND i.billing_month >= {y.start} AND i.billing_month < {y.next}""",
  {"y": "YEAR_ACTIVITY"})

t("T072", ["G019"], "facturation",
  ["Quel est le taux de factures payées en retard selon le mode de paiement ?",
   "Pour chaque mode de paiement, quel pourcentage des factures a été payé en retard ?"],
  """SELECT ct.payment_method, round(100.0 * count(*) FILTER (WHERE i.is_late) / count(*), 2) AS taux_retard_pct
     FROM kpi.v_invoices i JOIN crm.contracts ct ON ct.customer_id = i.customer_id
     GROUP BY ct.payment_method ORDER BY taux_retard_pct DESC""")

t("T073", ["G030", "G040"], "facturation",
  ["Combien de clients {region.de} ont eu au moins {k} factures payées en retard ou impayées en {y} ?",
   "Nombre de clients {region.de} ayant cumulé {k} incidents de paiement ou plus en {y} ?"],
  """SELECT count(*) AS nb_clients FROM (SELECT i.customer_id FROM kpi.v_invoices i
       JOIN kpi.v_customers c ON c.customer_id = i.customer_id JOIN ref.regions r ON r.region_id = c.region_id
       WHERE r.region_name = {region.sql} AND (i.is_late OR i.is_unpaid) AND i.billing_month >= {y.start} AND i.billing_month < {y.next}
       GROUP BY i.customer_id HAVING count(*) >= {k.sql}) AS x""",
  {"region": "REGION", "k": "N_TICKETS_HIGH", "y": "YEAR_ACTIVITY"})

t("T074", ["G030", "G040"], "facturation",
  ["Combien de clients actifs par province n'ont jamais eu de facture impayée ?",
   "Nombre de clients actifs sans aucune facture impayée, par province."],
  """SELECT r.region_name, count(*) AS nb_clients FROM kpi.v_customers c JOIN ref.regions r ON r.region_id = c.region_id
     WHERE c.is_active AND NOT EXISTS (SELECT 1 FROM kpi.v_invoices i WHERE i.customer_id = c.customer_id AND i.is_unpaid)
     GROUP BY r.region_name ORDER BY nb_clients DESC, r.region_name""")

t("T075", ["G019"], "facturation",
  ["Quel est le retard moyen de paiement, en jours, des factures payées en retard selon le mode de paiement ?",
   "En moyenne, combien de jours après l'échéance sont réglées les factures en retard, par mode de paiement ?"],
  """SELECT ct.payment_method, round(avg(i.days_late), 1) AS retard_moyen_jours FROM kpi.v_invoices i
     JOIN crm.contracts ct ON ct.customer_id = i.customer_id
     WHERE i.is_late GROUP BY ct.payment_method ORDER BY retard_moyen_jours DESC""")

t("T076", ["G014"], "facturation",
  ["Quel montant de factures impayées chaque province a-t-elle accumulé en {y} ?",
   "Montant des impayés par province pour l'année {y} ?"],
  """SELECT r.region_name, sum(i.amount_usd) AS montant_impaye_usd FROM kpi.v_invoices i
     JOIN kpi.v_customers c ON c.customer_id = i.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE i.is_unpaid AND i.billing_month >= {y.start} AND i.billing_month < {y.next}
     GROUP BY r.region_name ORDER BY montant_impaye_usd DESC, r.region_name""",
  {"y": "YEAR_ACTIVITY"})

t("T077", ["G018", "G092"], "facturation",
  ["Quelle part du chiffre d'affaires {y} provient des clients en fibre optique ?",
   "En {y}, quel pourcentage du chiffre d'affaires vient des clients fibre ?"],
  """WITH ca AS (SELECT cs.internet_service, sum(rv.revenue_usd) AS montant FROM kpi.v_customer_monthly_revenue rv
       JOIN crm.customer_services cs ON cs.customer_id = rv.customer_id
       WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next} GROUP BY cs.internet_service)
     SELECT round(100.0 * sum(montant) FILTER (WHERE internet_service = 'Fiber optic') / sum(montant), 2) AS part_fibre_pct FROM ca""",
  {"y": "YEAR_ACTIVITY"})

t("T078", ["G082"], "facturation",
  ["Donne le chiffre d'affaires de chaque mois de {y} avec son cumul depuis janvier.",
   "Chiffre d'affaires par mois en {y} et cumul de l'année."],
  """SELECT rv.revenue_month AS mois, sum(rv.revenue_usd) AS chiffre_affaires_usd,
       sum(sum(rv.revenue_usd)) OVER (ORDER BY rv.revenue_month) AS cumul_usd
     FROM kpi.v_customer_monthly_revenue rv WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next}
     GROUP BY rv.revenue_month ORDER BY mois""",
  {"y": "YEAR_ACTIVITY"})

t("T079", ["G097"], "facturation",
  ["Quel montant total de paiements a été encaissé en {m} ?",
   "Combien avons-nous encaissé en {m} ?"],
  """SELECT sum(pay.amount_usd) AS montant_encaisse_usd FROM billing.payments pay
     WHERE pay.payment_date >= {m.sql} AND pay.payment_date < {m.next}""",
  {"m": "MONTH"})

t("T080", ["O012", "G076"], "facturation",
  ["Combien de clients ont un montant mensuel supérieur à la moyenne de leur type de contrat ?",
   "Nombre de clients qui paient plus par mois que la moyenne de leur type de contrat ?"],
  """WITH moyennes AS (SELECT contract_type, avg(monthly_charges) AS moyenne FROM crm.contracts GROUP BY contract_type)
     SELECT count(*) AS nb_clients FROM crm.contracts ct JOIN moyennes m ON m.contract_type = ct.contract_type
     WHERE ct.monthly_charges > m.moyenne""")

t("T081", ["G017", "G010"], "facturation",
  ["Combien de clients actifs paient plus de {amount} dollars par mois {region.dans} ?",
   "Nombre de clients actifs {region.dans} dont la facture mensuelle dépasse {amount} USD ?"],
  """SELECT count(*) AS nb_clients FROM kpi.v_customers c JOIN crm.contracts ct ON ct.customer_id = c.customer_id
     JOIN ref.regions r ON r.region_id = c.region_id
     WHERE c.is_active AND r.region_name = {region.sql} AND ct.monthly_charges > {amount.sql}""",
  {"region": "REGION", "amount": "CHARGE"})

t("T082", ["G030"], "facturation",
  ["Combien de clients actifs paient {pay} ?",
   "Nombre de clients actifs dont le mode de paiement est {pay} ?"],
  """SELECT count(*) AS nb_clients FROM crm.contracts ct JOIN kpi.v_customers c ON c.customer_id = ct.customer_id
     WHERE c.is_active AND ct.payment_method = {pay.sql}""",
  {"pay": "PAYMENT"})

# =============================================================================
# E. Support client
# =============================================================================
t("T083", ["G039"], "support",
  ["Combien de tickets ont été ouverts chaque mois en {y} ?",
   "Donne le nombre de réclamations par mois pour {y}."],
  """SELECT date_trunc('month', t.opened_at)::date AS mois, count(*) AS nb_tickets FROM support.tickets t
     WHERE t.opened_at >= {y.start} AND t.opened_at < {y.next} GROUP BY mois ORDER BY mois""",
  {"y": "YEAR_ACTIVITY"})

t("T084", ["G039"], "support",
  ["Combien de tickets ont été ouverts par catégorie en {y} ?",
   "Répartition des tickets de {y} par catégorie."],
  """SELECT t.category, count(*) AS nb_tickets FROM support.tickets t
     WHERE t.opened_at >= {y.start} AND t.opened_at < {y.next} GROUP BY t.category ORDER BY nb_tickets DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T085", ["G034", "O006", "O026"], "support",
  ["Quel est le délai moyen de résolution des tickets, en heures, selon la priorité ?",
   "En combien d'heures un ticket est-il résolu en moyenne, par niveau de priorité ?"],
  """SELECT t.priority, round(avg(extract(epoch FROM t.closed_at - t.opened_at) / 3600)::numeric, 1) AS delai_moyen_heures
     FROM support.tickets t WHERE t.closed_at IS NOT NULL GROUP BY t.priority ORDER BY delai_moyen_heures""")

t("T086", ["G045"], "support",
  ["Combien de tickets sont encore ouverts, par catégorie ?",
   "Nombre de tickets non clôturés pour chaque catégorie ?"],
  """SELECT t.category, count(*) AS nb_tickets_ouverts FROM support.tickets t WHERE t.closed_at IS NULL
     GROUP BY t.category ORDER BY nb_tickets_ouverts DESC, t.category""")

t("T087", ["G083"], "support",
  ["Quelle est la note de satisfaction moyenne selon le canal de contact en {y} ?",
   "En {y}, compare la satisfaction moyenne des clients selon le canal utilisé."],
  """SELECT t.channel, round(avg(t.satisfaction_score), 2) AS satisfaction_moyenne FROM support.tickets t
     WHERE t.opened_at >= {y.start} AND t.opened_at < {y.next} AND t.satisfaction_score IS NOT NULL
     GROUP BY t.channel ORDER BY satisfaction_moyenne DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T088", ["G030", "O003"], "support",
  ["Quels clients ont ouvert plus de {k} tickets en {y} ?",
   "Liste les clients ayant ouvert plus de {k} réclamations en {y}."],
  """SELECT t.customer_id, count(*) AS nb_tickets FROM support.tickets t
     WHERE t.opened_at >= {y.start} AND t.opened_at < {y.next}
     GROUP BY t.customer_id HAVING count(*) > {k.sql} ORDER BY nb_tickets DESC, t.customer_id""",
  {"k": "N_TICKETS_HIGH", "y": "YEAR_ACTIVITY"})

t("T089", ["G098"], "support",
  ["Quel pourcentage des clients actifs a ouvert au moins un ticket au second semestre 2025 ?",
   "Entre juillet et décembre 2025, quelle part des clients actifs a contacté le support ?"],
  """SELECT round(100.0 * count(*) FILTER (WHERE EXISTS (SELECT 1 FROM support.tickets t WHERE t.customer_id = c.customer_id
       AND t.opened_at >= '2025-07-01' AND t.opened_at < '2026-01-01')) / count(*), 2) AS part_pct
     FROM kpi.v_customers c WHERE c.is_active""")

t("T090", ["G098", "O020"], "support",
  ["Quel est le taux de churn des clients qui ont ouvert un ticket de demande de résiliation, comparé aux autres ?",
   "Les clients ayant demandé une résiliation au support sont-ils vraiment partis ? Compare leur taux de churn avec celui des autres."],
  """SELECT EXISTS (SELECT 1 FROM support.tickets t WHERE t.customer_id = c.customer_id AND t.category = 'cancellation') AS a_demande_resiliation,
       round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct
     FROM kpi.v_customers c GROUP BY a_demande_resiliation ORDER BY a_demande_resiliation""")

t("T091", ["G028", "G039"], "support",
  ["Combien de tickets {cat} ont été ouverts {region.dans} en {y} ?",
   "Nombre de réclamations {cat} {region.dans} sur l'année {y} ?"],
  """SELECT count(*) AS nb_tickets FROM support.tickets t JOIN kpi.v_customers c ON c.customer_id = t.customer_id
     JOIN ref.regions r ON r.region_id = c.region_id
     WHERE t.category = {cat.sql} AND r.region_name = {region.sql} AND t.opened_at >= {y.start} AND t.opened_at < {y.next}""",
  {"cat": "TICKET_CAT", "region": "REGION", "y": "YEAR_ACTIVITY"})

t("T092", ["G069"], "support",
  ["Quelle est la satisfaction moyenne des clients selon leur état : actifs, dormants ou perdus ?",
   "Compare la note de satisfaction moyenne des clients perdus, dormants et actifs."],
  """SELECT c.customer_state, round(avg(t.satisfaction_score), 2) AS satisfaction_moyenne FROM support.tickets t
     JOIN kpi.v_customers c ON c.customer_id = t.customer_id WHERE t.satisfaction_score IS NOT NULL
     GROUP BY c.customer_state ORDER BY c.customer_state""")

t("T093", ["G037", "G089"], "support",
  ["Quelles sont les {n} provinces avec le plus de tickets liés au réseau en {y} ?",
   "Top {n} des provinces par nombre de réclamations réseau en {y}."],
  """SELECT r.region_name, count(*) AS nb_tickets FROM support.tickets t JOIN kpi.v_customers c ON c.customer_id = t.customer_id
     JOIN ref.regions r ON r.region_id = c.region_id
     WHERE t.category = 'network' AND t.opened_at >= {y.start} AND t.opened_at < {y.next}
     GROUP BY r.region_name ORDER BY nb_tickets DESC, r.region_name LIMIT {n.sql}""",
  {"n": "TOP_N_REG", "y": "YEAR_ACTIVITY"})

t("T094", ["G045"], "support",
  ["Combien de tickets de priorité {prio} ont été ouverts {ch} en {y} ?",
   "Nombre de tickets de priorité {prio} reçus {ch} en {y} ?"],
  """SELECT count(*) AS nb_tickets FROM support.tickets t
     WHERE t.priority = {prio.sql} AND t.channel = {ch.sql} AND t.opened_at >= {y.start} AND t.opened_at < {y.next}""",
  {"prio": "PRIORITY", "ch": "CHANNEL", "y": "YEAR_ACTIVITY"})

t("T095", ["O026"], "support",
  ["Quel est le canal le plus utilisé pour chaque catégorie de ticket ?",
   "Pour chaque catégorie de réclamation, quel canal de contact revient le plus souvent ?"],
  """SELECT t.category, mode() WITHIN GROUP (ORDER BY t.channel) AS canal_principal FROM support.tickets t
     GROUP BY t.category ORDER BY t.category""")

# =============================================================================
# F. Réseau
# =============================================================================
t("T096", ["G052", "G067"], "reseau",
  ["Combien de sites actifs y a-t-il par technologie {region.dans} ?",
   "Répartition des sites radio actifs {region.de} par technologie."],
  """SELECT si.technology, count(*) AS nb_sites FROM network.sites si JOIN ref.regions r ON r.region_id = si.region_id
     WHERE si.status = 'active' AND r.region_name = {region.sql} GROUP BY si.technology ORDER BY si.technology""",
  {"region": "REGION"})

t("T097", ["G055", "G049"], "reseau",
  ["Combien de sites {tech} ont été mis en service chaque année ?",
   "Nombre de mises en service de sites {tech} par année."],
  """SELECT extract(year FROM si.commissioning_date)::int AS annee, count(*) AS nb_sites FROM network.sites si
     WHERE si.technology = {tech.sql} GROUP BY annee ORDER BY annee""",
  {"tech": "SITE_TECH"})

t("T098", ["G011", "O029"], "reseau",
  ["Quelles technologies réseau sont déployées {region.dans} ?",
   "Liste les technologies radio présentes {region.dans}."],
  """SELECT DISTINCT si.technology FROM network.sites si JOIN ref.regions r ON r.region_id = si.region_id
     WHERE r.region_name = {region.sql} AND si.status <> 'decommissioned' ORDER BY si.technology""",
  {"region": "REGION"})

t("T099", ["G045"], "reseau",
  ["Combien d'incidents réseau ont eu lieu dans chaque province en {y} ?",
   "Nombre d'incidents réseau par province en {y}, du plus grand au plus petit."],
  """SELECT r.region_name, count(*) AS nb_incidents FROM network.incidents inc JOIN network.sites si ON si.site_id = inc.site_id
     JOIN ref.regions r ON r.region_id = si.region_id WHERE inc.started_at >= {y.start} AND inc.started_at < {y.next}
     GROUP BY r.region_name ORDER BY nb_incidents DESC, r.region_name""",
  {"y": "YEAR_ACTIVITY"})

t("T100", ["G034", "O006"], "reseau",
  ["Quelle est la durée moyenne des incidents résolus, en heures, selon leur cause ?",
   "En moyenne, combien d'heures dure un incident réseau pour chaque cause ?"],
  """SELECT inc.cause, round(avg(extract(epoch FROM inc.resolved_at - inc.started_at) / 3600)::numeric, 2) AS duree_moyenne_heures
     FROM network.incidents inc WHERE inc.resolved_at IS NOT NULL GROUP BY inc.cause ORDER BY duree_moyenne_heures DESC""")

t("T101", ["G089"], "reseau",
  ["Quels sont les {n} sites qui ont connu le plus d'incidents en {y} ?",
   "Top {n} des sites radio par nombre d'incidents en {y}."],
  """SELECT si.site_code, count(*) AS nb_incidents FROM network.incidents inc JOIN network.sites si ON si.site_id = inc.site_id
     WHERE inc.started_at >= {y.start} AND inc.started_at < {y.next}
     GROUP BY si.site_code ORDER BY nb_incidents DESC, si.site_code LIMIT {n.sql}""",
  {"n": "TOP_N", "y": "YEAR_ACTIVITY"})

t("T102", ["G045", "O020"], "reseau",
  ["Combien de clients ont été touchés par les incidents {sev} au cours du {q.court} ?",
   "Nombre total de clients impactés par des incidents {sev} pendant {q} ?"],
  """SELECT sum(inc.customers_impacted) AS clients_impactes FROM network.incidents inc
     WHERE inc.severity = {sev.sql} AND inc.started_at >= {q.start} AND inc.started_at < {q.next}""",
  {"sev": "SEVERITY", "q": "QUARTER"})

t("T103", ["G045"], "reseau",
  ["Quels incidents {sev} ont duré plus de 24 heures {region.dans} ?",
   "Liste les incidents {sev} {region.de} qui ont mis plus d'une journée à être résolus, avec leur site et leur date."],
  """SELECT inc.incident_id, si.site_code, inc.started_at, inc.resolved_at FROM network.incidents inc
     JOIN network.sites si ON si.site_id = inc.site_id JOIN ref.regions r ON r.region_id = si.region_id
     WHERE inc.severity = {sev.sql} AND r.region_name = {region.sql} AND inc.resolved_at - inc.started_at > interval '24 hours'
     ORDER BY inc.started_at, inc.incident_id""",
  {"sev": "SEVERITY", "region": "REGION"})

t("T104", ["G045", "G049"], "reseau",
  ["Combien d'incidents ont été causés par {cause} {region.dans} en {y} ?",
   "Nombre d'incidents dus à {cause} {region.dans} sur l'année {y} ?"],
  """SELECT count(*) AS nb_incidents FROM network.incidents inc JOIN network.sites si ON si.site_id = inc.site_id
     JOIN ref.regions r ON r.region_id = si.region_id
     WHERE inc.cause = {cause.sql} AND r.region_name = {region.sql} AND inc.started_at >= {y.start} AND inc.started_at < {y.next}""",
  {"cause": "CAUSE", "region": "REGION", "y": "YEAR_ACTIVITY"})

t("T105", ["O004", "G028"], "reseau",
  ["Combien de sites actifs par province n'ont connu aucun incident en {y} ?",
   "Nombre de sites actifs sans aucun incident en {y}, par province."],
  """SELECT r.region_name, count(*) AS nb_sites FROM network.sites si JOIN ref.regions r ON r.region_id = si.region_id
     WHERE si.status = 'active' AND NOT EXISTS (SELECT 1 FROM network.incidents inc WHERE inc.site_id = si.site_id
       AND inc.started_at >= {y.start} AND inc.started_at < {y.next})
     GROUP BY r.region_name ORDER BY nb_sites DESC, r.region_name""",
  {"y": "YEAR_ACTIVITY"})

t("T106", ["O004", "G034"], "reseau",
  ["Quelles provinces ont enregistré plus de {k} incidents critiques en {y} ?",
   "Liste les provinces avec plus de {k} incidents critiques sur l'année {y}."],
  """SELECT r.region_name, count(*) AS nb_incidents_critiques FROM network.incidents inc
     JOIN network.sites si ON si.site_id = inc.site_id JOIN ref.regions r ON r.region_id = si.region_id
     WHERE inc.severity = 'critical' AND inc.started_at >= {y.start} AND inc.started_at < {y.next}
     GROUP BY r.region_name HAVING count(*) > {k.sql} ORDER BY nb_incidents_critiques DESC, r.region_name""",
  {"k": "N_INCIDENTS", "y": "YEAR_ACTIVITY"})

t("T107", ["G048", "G024"], "investissements",
  ["Quel est le montant total investi dans le réseau par province en {y} ?",
   "Investissements réseau par province pour l'année {y}, du plus élevé au plus faible."],
  """SELECT r.region_name, sum(inv.amount_usd) AS investissement_usd FROM network.investments inv
     JOIN ref.regions r ON r.region_id = inv.region_id
     WHERE inv.investment_date >= {y.start} AND inv.investment_date < {y.next}
     GROUP BY r.region_name ORDER BY investissement_usd DESC""",
  {"y": "YEAR_INVEST"})

t("T108", ["G007"], "investissements",
  ["Liste les investissements réseau dans {tech} réalisés en {y}.",
   "Quels investissements consacrés à {tech} ont été faits en {y} ?"],
  """SELECT inv.investment_id, r.region_name, inv.investment_date, inv.category, inv.amount_usd FROM network.investments inv
     JOIN ref.regions r ON r.region_id = inv.region_id
     WHERE inv.technology = {tech.sql} AND inv.investment_date >= {y.start} AND inv.investment_date < {y.next}
     ORDER BY inv.investment_date, inv.investment_id""",
  {"tech": "INV_TECH", "y": "YEAR_INVEST"})

t("T109", ["G024"], "investissements",
  ["Quel est le plus gros investissement réseau réalisé {region.dans} entre 2020 et 2025 ?",
   "Montant maximal d'un investissement réseau {region.dans} sur 2020-2025 ?"],
  """SELECT max(inv.amount_usd) AS investissement_max_usd FROM network.investments inv JOIN ref.regions r ON r.region_id = inv.region_id
     WHERE r.region_name = {region.sql} AND inv.investment_date BETWEEN '2020-01-01' AND '2025-12-31'""",
  {"region": "REGION"})

t("T110", ["G082"], "investissements",
  ["Quelle part des investissements réseau de {y} a été réalisée chaque trimestre ?",
   "Répartis en pourcentage les investissements de {y} par trimestre."],
  """SELECT extract(quarter FROM inv.investment_date)::int AS trimestre, sum(inv.amount_usd) AS investissement_usd,
       round(100.0 * sum(inv.amount_usd) / sum(sum(inv.amount_usd)) OVER (), 2) AS part_pct
     FROM network.investments inv WHERE inv.investment_date >= {y.start} AND inv.investment_date < {y.next}
     GROUP BY trimestre ORDER BY trimestre""",
  {"y": "YEAR_INVEST"})

t("T111", ["G086"], "investissements",
  ["Quels sont les {n} plus gros investissements dans {tech}, avec leur année ?",
   "Top {n} des investissements dans {tech} par montant, et l'année de chacun."],
  """SELECT investment_id, annee, amount_usd FROM (
       SELECT inv.investment_id, extract(year FROM inv.investment_date)::int AS annee, inv.amount_usd,
         rank() OVER (ORDER BY inv.amount_usd DESC, inv.investment_id) AS rang
       FROM network.investments inv WHERE inv.technology = {tech.sql}) AS x
     WHERE rang <= {n.sql} ORDER BY rang""",
  {"n": "TOP_N", "tech": "INV_TECH"})

t("T112", ["G037"], "investissements",
  ["Quelles sont les {n} provinces qui ont reçu le plus d'investissements réseau entre 2020 et 2025 ?",
   "Top {n} des provinces par montant total investi dans le réseau depuis 2020."],
  """SELECT r.region_name, sum(inv.amount_usd) AS investissement_usd FROM network.investments inv
     JOIN ref.regions r ON r.region_id = inv.region_id GROUP BY r.region_name
     ORDER BY investissement_usd DESC LIMIT {n.sql}""",
  {"n": "TOP_N_REG"})

t("T113", ["G054", "O001"], "investissements",
  ["Quel est l'investissement réseau annuel moyen de chaque province sur 2020-2025 ?",
   "En moyenne, combien chaque province reçoit-elle d'investissements réseau par an depuis 2020 ?"],
  """SELECT region_name, round(avg(total_annuel), 2) AS investissement_annuel_moyen_usd FROM (
       SELECT r.region_name, extract(year FROM inv.investment_date) AS annee, sum(inv.amount_usd) AS total_annuel
       FROM network.investments inv JOIN ref.regions r ON r.region_id = inv.region_id GROUP BY r.region_name, annee) AS x
     GROUP BY region_name ORDER BY investissement_annuel_moyen_usd DESC""")

t("T114", ["G044", "G048"], "investissements",
  ["Combien d'investissements {cat} ont été réalisés et pour quel montant total en {y} ?",
   "Nombre et montant des investissements {cat} en {y} ?"],
  """SELECT count(*) AS nb_investissements, sum(inv.amount_usd) AS montant_usd FROM network.investments inv
     WHERE inv.category = {cat.sql} AND inv.investment_date >= {y.start} AND inv.investment_date < {y.next}""",
  {"cat": "INV_CAT", "y": "YEAR_INVEST"})

t("T115", ["G056", "G067", "O022"], "investissements",
  ["Pour chaque province, donne le nombre de sites actifs et le montant total investi dans le réseau depuis 2020.",
   "Nombre de sites actifs et investissements cumulés 2020-2025 par province."],
  """WITH sites AS (SELECT region_id, count(*) AS nb_sites FROM network.sites WHERE status = 'active' GROUP BY region_id),
          inv AS (SELECT region_id, sum(amount_usd) AS investissement_usd FROM network.investments GROUP BY region_id)
     SELECT r.region_name, coalesce(s.nb_sites, 0) AS nb_sites_actifs, coalesce(i.investissement_usd, 0) AS investissement_usd
     FROM ref.regions r LEFT JOIN sites s ON s.region_id = r.region_id LEFT JOIN inv i ON i.region_id = r.region_id
     ORDER BY r.region_name""")

t("T116", ["G054"], "investissements",
  ["Quel est le montant investi dans le réseau par client actif dans chaque province en {y} ?",
   "Investissement réseau rapporté au nombre de clients actifs, par province, pour {y}."],
  """WITH inv AS (SELECT region_id, sum(amount_usd) AS montant FROM network.investments
                 WHERE investment_date >= {y.start} AND investment_date < {y.next} GROUP BY region_id),
          cli AS (SELECT region_id, count(*) AS nb_clients FROM kpi.v_customers WHERE is_active GROUP BY region_id)
     SELECT r.region_name, round(inv.montant / cli.nb_clients, 2) AS investissement_par_client_usd
     FROM ref.regions r JOIN inv ON inv.region_id = r.region_id JOIN cli ON cli.region_id = r.region_id
     ORDER BY investissement_par_client_usd DESC""",
  {"y": "YEAR_INVEST"})

t("T117", ["G045", "O004"], "reseau",
  ["Combien d'incidents pour 100 sites chaque province a-t-elle eu en {y} ?",
   "Taux d'incidents pour 100 sites par province en {y}."],
  """WITH inc AS (SELECT si.region_id, count(*) AS nb_incidents FROM network.incidents i JOIN network.sites si ON si.site_id = i.site_id
                 WHERE i.started_at >= {y.start} AND i.started_at < {y.next} GROUP BY si.region_id),
          sit AS (SELECT region_id, count(*) AS nb_sites FROM network.sites GROUP BY region_id)
     SELECT r.region_name, round(100.0 * inc.nb_incidents / sit.nb_sites, 1) AS incidents_pour_100_sites
     FROM ref.regions r JOIN inc ON inc.region_id = r.region_id JOIN sit ON sit.region_id = r.region_id
     ORDER BY incidents_pour_100_sites DESC, r.region_name""",
  {"y": "YEAR_ACTIVITY"})

# =============================================================================
# G. Analyses croisées
# =============================================================================
t("T118", ["G091", "G092"], "transverse",
  ["Pour chaque province, donne le chiffre d'affaires {y}, le nombre de clients facturés et l'ARPU mensuel.",
   "Chiffre d'affaires, nombre de clients facturés et ARPU par province en {y}."],
  """SELECT r.region_name, sum(rv.revenue_usd) AS chiffre_affaires_usd, count(DISTINCT rv.customer_id) AS nb_clients_factures,
       round(sum(rv.revenue_usd) / nullif(count(*) FILTER (WHERE rv.arpu_eligible), 0), 2) AS arpu_usd
     FROM kpi.v_customer_monthly_revenue rv JOIN kpi.v_customers c ON c.customer_id = rv.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next} GROUP BY r.region_name ORDER BY chiffre_affaires_usd DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T119", ["G089", "G077"], "transverse",
  ["Classe les provinces selon leur taux de churn en {y}, avec leur rang.",
   "Donne le rang de chaque province selon son taux de perte de clients en {y}."],
  """SELECT region_name, taux_churn_pct, rank() OVER (ORDER BY taux_churn_pct DESC) AS rang FROM (
       SELECT r.region_name, round(100.0 * count(*) FILTER (WHERE b.is_lost_in_period) / count(*), 2) AS taux_churn_pct
       FROM kpi.v_churn_base b JOIN ref.regions r ON r.region_id = b.region_id WHERE b.period_year = {y} GROUP BY r.region_name) AS x
     ORDER BY rang, region_name""",
  {"y": "YEAR_ACTIVITY"})

t("T120", ["G087", "G084"], "transverse",
  ["Quelle est la variation du chiffre d'affaires d'un mois sur l'autre en {y} ?",
   "Pour chaque mois de {y}, donne le chiffre d'affaires et l'écart avec le mois précédent."],
  """SELECT mois, chiffre_affaires_usd, chiffre_affaires_usd - lag(chiffre_affaires_usd) OVER (ORDER BY mois) AS ecart_usd FROM (
       SELECT rv.revenue_month AS mois, sum(rv.revenue_usd) AS chiffre_affaires_usd FROM kpi.v_customer_monthly_revenue rv
       WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next} GROUP BY rv.revenue_month) AS x ORDER BY mois""",
  {"y": "YEAR_ACTIVITY"})

t("T121", ["G094", "G095", "O020"], "transverse",
  ["Combien de clients en fibre optique {region.dans} ont ouvert un ticket réseau puis ont été perdus en {y} ?",
   "Nombre de clients fibre {region.de} ayant signalé un problème réseau puis perdus en {y} ?"],
  """SELECT count(DISTINCT c.customer_id) AS nb_clients FROM kpi.v_customers c
     JOIN crm.customer_services cs ON cs.customer_id = c.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     JOIN support.tickets t ON t.customer_id = c.customer_id
     WHERE cs.internet_service = 'Fiber optic' AND r.region_name = {region.sql} AND t.category = 'network'
       AND c.lost_date >= {y.start} AND c.lost_date < {y.next} AND t.opened_at::date <= c.lost_date""",
  {"region": "REGION", "y": "YEAR_ACTIVITY"})

t("T122", ["G095"], "transverse",
  ["Quelle est la consommation data mensuelle moyenne des clients inscrits avant {y} ?",
   "Combien de Go par mois consomment en moyenne les clients arrivés avant {y} ?"],
  """SELECT round(avg(u.data_gb), 2) AS data_moyenne_go FROM usage.monthly_usage u JOIN kpi.v_customers c ON c.customer_id = u.customer_id
     WHERE c.signup_date < {y.start}""",
  {"y": "YEAR_SIGNUP"})

t("T123", ["G069"], "transverse",
  ["Répartis les clients par tranche d'ancienneté (moins d'un an, 1 à 3 ans, plus de 3 ans) avec le taux de churn de chaque tranche.",
   "Pour chaque tranche d'ancienneté (< 12 mois, 12-36 mois, > 36 mois), combien de clients et quel taux de churn ?"],
  """SELECT CASE WHEN c.tenure_months < 12 THEN 'moins de 12 mois' WHEN c.tenure_months <= 36 THEN '12 à 36 mois' ELSE 'plus de 36 mois' END AS tranche,
       count(*) AS nb_clients, round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct
     FROM kpi.v_customers c GROUP BY tranche ORDER BY min(c.tenure_months)""")

t("T124", ["G014", "O012"], "transverse",
  ["Combien de clients perdus en {y} avaient une dernière facture impayée ?",
   "Parmi les clients perdus en {y}, combien sont partis en laissant leur dernière facture impayée ?"],
  """SELECT count(*) AS nb_clients FROM kpi.v_customers c
     WHERE c.lost_date >= {y.start} AND c.lost_date < {y.next}
       AND (SELECT i.payment_state FROM kpi.v_invoices i WHERE i.customer_id = c.customer_id ORDER BY i.billing_month DESC LIMIT 1) = 'unpaid'""",
  {"y": "YEAR_ACTIVITY"})

t("T125", ["G056", "O004"], "transverse",
  ["Pour chaque province, compare en {y} le taux de churn et le nombre moyen d'incidents par site.",
   "Taux de perte de clients et incidents moyens par site, province par province, en {y}."],
  """WITH churn AS (SELECT b.region_id, round(100.0 * count(*) FILTER (WHERE b.is_lost_in_period) / count(*), 2) AS taux_churn_pct
                   FROM kpi.v_churn_base b WHERE b.period_year = {y} GROUP BY b.region_id),
          inc AS (SELECT si.region_id, round(count(i.incident_id)::numeric / count(DISTINCT si.site_id), 2) AS incidents_par_site
                  FROM network.sites si LEFT JOIN network.incidents i ON i.site_id = si.site_id
                    AND i.started_at >= {y.start} AND i.started_at < {y.next} GROUP BY si.region_id)
     SELECT r.region_name, churn.taux_churn_pct, inc.incidents_par_site FROM ref.regions r
     JOIN churn ON churn.region_id = r.region_id JOIN inc ON inc.region_id = r.region_id ORDER BY churn.taux_churn_pct DESC, r.region_name""",
  {"y": "YEAR_ACTIVITY"})

t("T126", ["O016", "O023"], "transverse",
  ["Quels clients actifs {region.dans} ont à la fois un forfait 5G et un accès en fibre optique ?",
   "Liste les clients actifs {region.de} abonnés à un forfait mobile 5G et à la fibre."],
  """SELECT c.customer_id FROM kpi.v_customers c JOIN ref.regions r ON r.region_id = c.region_id
     WHERE c.is_active AND r.region_name = {region.sql}
       AND EXISTS (SELECT 1 FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
                   WHERE s.customer_id = c.customer_id AND s.status = 'active' AND p.technology = '5G')
       AND EXISTS (SELECT 1 FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
                   WHERE s.customer_id = c.customer_id AND s.status = 'active' AND p.technology = 'Fiber optic')
     ORDER BY c.customer_id""",
  {"region": "REGION_5G"})

t("T127", ["O005", "G038"], "transverse",
  ["Quel est le montant total facturé en {y} par type de contrat et par mode de paiement ?",
   "Croise type de contrat et mode de paiement : quel montant a été facturé en {y} pour chaque combinaison ?"],
  """SELECT ct.contract_type, ct.payment_method, sum(i.amount_usd) AS montant_usd FROM billing.invoices i
     JOIN crm.contracts ct ON ct.customer_id = i.customer_id
     WHERE i.billing_month >= {y.start} AND i.billing_month < {y.next}
     GROUP BY ct.contract_type, ct.payment_method ORDER BY ct.contract_type, ct.payment_method""",
  {"y": "YEAR_ACTIVITY"})

t("T128", ["G020", "G006"], "transverse",
  ["Combien de clients actifs n'ont ouvert aucun ticket depuis le début de 2024 ?",
   "Nombre de clients actifs qui n'ont jamais contacté le support en 2024 et 2025 ?"],
  """SELECT count(*) AS nb_clients FROM kpi.v_customers c LEFT JOIN support.tickets t ON t.customer_id = c.customer_id
     WHERE c.is_active AND t.ticket_id IS NULL""")

# =============================================================================
# H. Questions simples (une table, une condition au plus)
# =============================================================================
t("T129", ["G043"], "forfaits",
  ["Combien de forfaits {pt} proposons-nous ?", "Quel est le nombre de forfaits {pt} au catalogue ?"],
  """SELECT count(*) AS nb_forfaits FROM catalog.plans p WHERE p.plan_type = {pt.sql}""",
  {"pt": "PLAN_TYPE"})

t("T130", ["G008"], "forfaits",
  ["Quel est le prix mensuel du forfait « {plan} » ?", "Combien coûte le forfait {plan} par mois ?"],
  """SELECT p.monthly_price_usd FROM catalog.plans p WHERE p.plan_name = {plan.sql}""",
  {"plan": "PLAN"})

t("T131", ["G023"], "forfaits",
  ["Quel volume de data est inclus dans le forfait « {plan} » ?", "Combien de Go de data comprend le forfait {plan} ?"],
  """SELECT coalesce(p.data_allowance_gb::text, 'illimité') AS data_incluse_go FROM catalog.plans p WHERE p.plan_name = {plan.sql}""",
  {"plan": "PLAN"})

t("T132", ["G008"], "forfaits",
  ["Quand le forfait « {plan} » a-t-il été lancé ?", "Quelle est la date de lancement du forfait {plan} ?"],
  """SELECT p.launch_date FROM catalog.plans p WHERE p.plan_name = {plan.sql}""",
  {"plan": "PLAN"})

t("T133", ["G043"], "clients",
  ["Quelle est la population estimée {region.de} ?", "Combien d'habitants compte la province {region.de} selon notre référentiel ?"],
  """SELECT r.population FROM ref.regions r WHERE r.region_name = {region.sql}""",
  {"region": "REGION"})

t("T134", ["G043"], "clients",
  ["Quel est le chef-lieu de la province {region.de} ?", "Quelle ville est le chef-lieu {region.de} ?"],
  """SELECT r.chief_town FROM ref.regions r WHERE r.region_name = {region.sql}""",
  {"region": "REGION"})

t("T135", ["G052"], "reseau",
  ["Combien de sites radio {tech} compte le réseau ?", "Quel est le nombre total de sites {tech} ?"],
  """SELECT count(*) AS nb_sites FROM network.sites si WHERE si.technology = {tech.sql}""",
  {"tech": "SITE_TECH"})

t("T136", ["G012"], "reseau",
  ["Combien de sites sont {st} ?", "Quel est le nombre de sites radio {st} ?"],
  """SELECT count(*) AS nb_sites FROM network.sites si WHERE si.status = {st.sql}""",
  {"st": "SITE_STATUS"})

t("T137", ["G005"], "services",
  ["Dans toute la base clients, actifs et résiliés compris, combien ont souscrit {option} ?", "Sur l'ensemble des clients (y compris résiliés), combien sont abonnés à {option} ?"],
  """SELECT count(*) AS nb_clients FROM crm.customer_services cs WHERE cs.{option.sql}""",
  {"option": "OPTION"})

t("T138", ["G026"], "services",
  ["Dans toute la base clients, actifs et résiliés compris, combien ont un accès Internet {internet} ?", "Sur l'ensemble des clients (y compris résiliés), combien sont raccordés {internet} ?"],
  """SELECT count(*) AS nb_clients FROM crm.customer_services cs WHERE cs.internet_service = {internet.sql}""",
  {"internet": "INTERNET"})

t("T139", ["G045"], "reseau",
  ["Combien d'incidents {sev} ont été enregistrés au total ?", "Quel est le nombre total d'incidents réseau {sev} ?"],
  """SELECT count(*) AS nb_incidents FROM network.incidents inc WHERE inc.severity = {sev.sql}""",
  {"sev": "SEVERITY"})

t("T140", ["G039"], "support",
  ["Combien de tickets ont été ouverts {ch} ?", "Quel est le nombre de réclamations reçues {ch} ?"],
  """SELECT count(*) AS nb_tickets FROM support.tickets t WHERE t.channel = {ch.sql}""",
  {"ch": "CHANNEL"})

t("T141", ["G047"], "clients",
  ["Combien de contrats {contract.nom} avons-nous signés au total ?", "Quel est le nombre total de contrats {contract} ?"],
  """SELECT count(*) AS nb_contrats FROM crm.contracts ct WHERE ct.contract_type = {contract.sql}""",
  {"contract": "CONTRACT"})

t("T142", ["G019"], "facturation",
  ["Dans toute la base, combien de clients ont choisi la facture électronique, sans papier ?",
   "Sur l'ensemble des contrats, actifs et résiliés, combien sont en facturation dématérialisée ?",
   "Tous clients confondus, combien reçoivent leurs factures sans papier ?"],
  """SELECT count(*) AS nb_clients FROM crm.contracts ct WHERE ct.paperless_billing""")

t("T143", ["G023"], "forfaits",
  ["Quels forfaits offrent la data illimitée ?", "Liste les forfaits sans limite de data.",
   "Quels sont les forfaits illimités du catalogue ?"],
  """SELECT p.plan_name FROM catalog.plans p WHERE p.data_allowance_gb IS NULL ORDER BY p.plan_name""")

t("T144", ["G017"], "facturation",
  ["Quel est le montant mensuel moyen de l'ensemble des contrats ?",
   "En moyenne, combien un client paie-t-il par mois, tous contrats confondus ?",
   "Quelle est la facture mensuelle moyenne sur toute la base ?"],
  """SELECT round(avg(ct.monthly_charges), 2) AS montant_mensuel_moyen FROM crm.contracts ct""")

t("T145", ["G006"], "forfaits",
  ["Combien d'abonnements ont été résiliés ?", "Quel est le nombre total d'abonnements terminés ?",
   "Combien de lignes et d'accès sont aujourd'hui résiliés ?"],
  """SELECT count(*) AS nb_abonnements FROM crm.subscriptions s WHERE s.status = 'terminated'""")

t("T146", ["G024"], "investissements",
  ["Combien d'investissements réseau ont dépassé {amount} dollars ?", "Nombre d'investissements réseau supérieurs à {amount} dollars ?"],
  """SELECT count(*) AS nb_investissements FROM network.investments inv WHERE inv.amount_usd > {amount.sql}""",
  {"amount": "INV_AMOUNT"})

t("T147", ["G003"], "clients",
  ["Combien de clients se sont inscrits depuis le début de {y} ?", "Nombre de clients arrivés depuis le 1er janvier {y} ?"],
  """SELECT count(*) AS nb_clients FROM kpi.v_customers c WHERE c.signup_date >= {y.start}""",
  {"y": "YEAR_SIGNUP"})

t("T148", ["G020"], "clients",
  ["Dans toute la base clients, combien ont plus de {n} mois d'ancienneté ?", "Tous clients confondus (actifs et résiliés), combien ont une ancienneté supérieure à {n} mois ?"],
  """SELECT count(*) AS nb_clients FROM kpi.v_customers c WHERE c.tenure_months > {n.sql}""",
  {"n": "TENURE"})

t("T149", ["G041"], "facturation",
  ["Combien de factures ont été émises pour {m} ?", "Quel est le nombre de factures du mois de {m} ?"],
  """SELECT count(*) AS nb_factures FROM billing.invoices i WHERE i.billing_month = {m.sql}""",
  {"m": "MONTH"})

# =============================================================================
# I. Adaptations des graines Gretel restantes
# =============================================================================
t("T150", ["G012"], "reseau",
  ["Liste les sites en maintenance {region.dans}, avec leur technologie et leur date de mise en service.",
   "Quels sites {region.de} sont actuellement en maintenance ?"],
  """SELECT si.site_code, si.technology, si.commissioning_date FROM network.sites si JOIN ref.regions r ON r.region_id = si.region_id
     WHERE si.status = 'maintenance' AND r.region_name = {region.sql} ORDER BY si.site_code""",
  {"region": "REGION"})

t("T151", ["G029"], "forfaits",
  ["Combien de clients {region.dans} ont un forfait mobile actif avec un volume de data limité ?",
   "Nombre d'abonnés mobiles {region.de} dont le forfait actif n'est pas illimité ?"],
  """SELECT count(DISTINCT s.customer_id) AS nb_clients FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
     JOIN kpi.v_customers c ON c.customer_id = s.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE s.status = 'active' AND p.plan_type = 'mobile' AND p.data_allowance_gb IS NOT NULL AND r.region_name = {region.sql}""",
  {"region": "REGION"})

t("T152", ["G031", "G049"], "forfaits",
  ["Combien de nouvelles lignes mobiles ont été ouvertes dans chaque province en {m} ?",
   "Nombre d'activations de lignes mobiles par province en {m} ?"],
  """SELECT r.region_name, count(*) AS nb_nouvelles_lignes FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
     JOIN kpi.v_customers c ON c.customer_id = s.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE p.plan_type = 'mobile' AND s.start_date >= {m.sql} AND s.start_date < {m.next}
     GROUP BY r.region_name ORDER BY nb_nouvelles_lignes DESC, r.region_name""",
  {"m": "MONTH"})

t("T153", ["G032"], "usage",
  ["Quelle est la consommation data moyenne par jour des clients avec engagement, par province, en {y} ?",
   "En {y}, combien de Go par jour consomment en moyenne les clients sous contrat d'un ou deux ans, dans chaque province ?"],
  """SELECT r.region_name,
       round(avg(u.data_gb / extract(day FROM (u.usage_month + interval '1 month' - interval '1 day'))), 3) AS data_moyenne_jour_go
     FROM usage.monthly_usage u JOIN crm.contracts ct ON ct.customer_id = u.customer_id
     JOIN kpi.v_customers c ON c.customer_id = u.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE ct.contract_type IN ('One year', 'Two year') AND u.usage_month >= {y.start} AND u.usage_month < {y.next}
     GROUP BY r.region_name ORDER BY data_moyenne_jour_go DESC, r.region_name""",
  {"y": "YEAR_ACTIVITY"})

t("T154", ["G033"], "usage",
  ["Quelle a été la consommation data totale de chaque client {region.de} perdus en {y} ?",
   "Pour les clients {region.de} partis en {y}, donne le volume total de data consommé par chacun."],
  """SELECT u.customer_id, round(sum(u.data_gb), 2) AS data_totale_go FROM usage.monthly_usage u
     JOIN kpi.v_customers c ON c.customer_id = u.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE r.region_name = {region.sql} AND c.lost_date >= {y.start} AND c.lost_date < {y.next}
     GROUP BY u.customer_id HAVING sum(u.data_gb) > 0 ORDER BY data_totale_go DESC, u.customer_id""",
  {"region": "REGION", "y": "YEAR_ACTIVITY"})

t("T155", ["G042"], "forfaits",
  ["Quel est le forfait mobile le plus souscrit dans chaque province ?",
   "Pour chaque province, quel forfait mobile compte le plus d'abonnements actifs ?"],
  """SELECT DISTINCT ON (r.region_name) r.region_name, p.plan_name, count(*) AS nb_abonnements
     FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
     JOIN kpi.v_customers c ON c.customer_id = s.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE s.status = 'active' AND p.plan_type = 'mobile'
     GROUP BY r.region_name, p.plan_name ORDER BY r.region_name, nb_abonnements DESC, p.plan_name""")

t("T156", ["G050"], "forfaits",
  ["Quel est le prix catalogue moyen des forfaits Internet fixe souscrits par les clients actifs de chaque province ?",
   "Par province, combien coûte en moyenne le forfait Internet fixe des abonnés actifs ?"],
  """SELECT r.region_name, round(avg(p.monthly_price_usd), 2) AS prix_moyen_usd FROM crm.subscriptions s
     JOIN catalog.plans p ON p.plan_id = s.plan_id JOIN kpi.v_customers c ON c.customer_id = s.customer_id
     JOIN ref.regions r ON r.region_id = c.region_id
     WHERE s.status = 'active' AND p.plan_type = 'broadband' GROUP BY r.region_name ORDER BY prix_moyen_usd DESC, r.region_name""")

t("T157", ["G058"], "usage",
  ["Quelle est la consommation data moyenne en {m} selon le forfait Internet fixe du client ?",
   "En {m}, combien de Go consomment en moyenne les clients de chaque forfait Internet fixe ?"],
  """SELECT p.plan_name, round(avg(u.data_gb), 2) AS data_moyenne_go FROM usage.monthly_usage u
     JOIN crm.subscriptions s ON s.customer_id = u.customer_id JOIN catalog.plans p ON p.plan_id = s.plan_id
     WHERE p.plan_type = 'broadband' AND u.usage_month = {m.sql}
       AND s.start_date < {m.next} AND (s.end_date IS NULL OR s.end_date >= {m.sql})
     GROUP BY p.plan_name ORDER BY data_moyenne_go DESC""",
  {"m": "MONTH"})

t("T158", ["G062"], "usage",
  ["Quelle est la consommation data de chaque client senior {region.dans} en {m} ?",
   "Donne, pour {m}, le volume de data de chaque client de 65 ans et plus {region.de}."],
  """SELECT u.customer_id, u.data_gb FROM usage.monthly_usage u JOIN kpi.v_customers c ON c.customer_id = u.customer_id
     JOIN ref.regions r ON r.region_id = c.region_id
     WHERE c.senior_citizen AND r.region_name = {region.sql} AND u.usage_month = {m.sql}
     ORDER BY u.data_gb DESC, u.customer_id""",
  {"region": "REGION", "m": "MONTH"})

t("T159", ["G063", "O006"], "reseau",
  ["Pour chaque site {region.de}, donne le nombre d'incidents et leur durée moyenne en heures pendant {q}.",
   "Nombre d'incidents et durée moyenne de résolution par site {region.dans} au {q.court} ?"],
  """SELECT si.site_code, count(*) AS nb_incidents,
       round(avg(extract(epoch FROM inc.resolved_at - inc.started_at) / 3600)::numeric, 2) AS duree_moyenne_heures
     FROM network.incidents inc JOIN network.sites si ON si.site_id = inc.site_id JOIN ref.regions r ON r.region_id = si.region_id
     WHERE r.region_name = {region.sql} AND inc.started_at >= {q.start} AND inc.started_at < {q.next}
     GROUP BY si.site_code ORDER BY nb_incidents DESC, si.site_code""",
  {"region": "REGION", "q": "QUARTER"})

t("T160", ["G073", "G074"], "usage",
  ["Donne la consommation mensuelle en {y} des {n} clients {region.de} qui ont consommé le plus de data cette année-là.",
   "Mois par mois en {y}, quelle a été la consommation des {n} plus gros consommateurs de data {region.de} ?"],
  """WITH top_clients AS (SELECT u.customer_id FROM usage.monthly_usage u JOIN kpi.v_customers c ON c.customer_id = u.customer_id
       JOIN ref.regions r ON r.region_id = c.region_id
       WHERE r.region_name = {region.sql} AND u.usage_month >= {y.start} AND u.usage_month < {y.next}
       GROUP BY u.customer_id ORDER BY sum(u.data_gb) DESC, u.customer_id LIMIT {n.sql})
     SELECT u.customer_id, u.usage_month, u.data_gb FROM usage.monthly_usage u JOIN top_clients t ON t.customer_id = u.customer_id
     WHERE u.usage_month >= {y.start} AND u.usage_month < {y.next} ORDER BY u.customer_id, u.usage_month""",
  {"y": "YEAR_ACTIVITY", "n": "TOP_N", "region": "REGION"})

t("T161", ["G075"], "forfaits",
  ["Quels forfaits comptent plus de {k} abonnés actifs {region.dans} ?",
   "Liste les forfaits ayant plus de {k} abonnements actifs {region.dans}."],
  """SELECT p.plan_name, count(*) AS nb_abonnements FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
     JOIN kpi.v_customers c ON c.customer_id = s.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE s.status = 'active' AND r.region_name = {region.sql}
     GROUP BY p.plan_name HAVING count(*) > {k.sql} ORDER BY nb_abonnements DESC, p.plan_name""",
  {"k": "N_SUBS", "region": "REGION"})

t("T162", ["G080"], "facturation",
  ["Quels sont les {n} clients actifs qui paient le plus par mois dans chaque province ?",
   "Pour chaque province, liste les {n} clients actifs ayant la facture mensuelle la plus élevée."],
  """SELECT region_name, customer_id, monthly_charges FROM (
       SELECT r.region_name, c.customer_id, ct.monthly_charges,
         row_number() OVER (PARTITION BY r.region_name ORDER BY ct.monthly_charges DESC, c.customer_id) AS rang
       FROM kpi.v_customers c JOIN crm.contracts ct ON ct.customer_id = c.customer_id JOIN ref.regions r ON r.region_id = c.region_id
       WHERE c.is_active) AS x
     WHERE rang <= {n.sql} ORDER BY region_name, rang""",
  {"n": "TOP_N"})

# =============================================================================
# J. Opérations ensemblistes et CASE (couverture des graines « set operations »)
# =============================================================================
t("T163", ["G100", "G099"], "forfaits",
  ["Affiche sur deux lignes, {region.dans}, le nombre de lignes mobiles actives puis le nombre d'accès Internet fixe actifs.",
   "Donne {region.dans} le total des abonnements mobiles actifs et celui des accès Internet fixe actifs, chacun sur sa ligne."],
  """SELECT 'mobile' AS type_abonnement, count(*) AS nb_abonnements FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
       JOIN kpi.v_customers c ON c.customer_id = s.customer_id JOIN ref.regions r ON r.region_id = c.region_id
       WHERE s.status = 'active' AND p.plan_type = 'mobile' AND r.region_name = {region.sql}
     UNION ALL
     SELECT 'Internet fixe', count(*) FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
       JOIN kpi.v_customers c ON c.customer_id = s.customer_id JOIN ref.regions r ON r.region_id = c.region_id
       WHERE s.status = 'active' AND p.plan_type = 'broadband' AND r.region_name = {region.sql}""",
  {"region": "REGION"})

t("T164", ["G096", "G099"], "forfaits",
  ["Combien de clients actifs {region.dans} ont une ligne mobile mais aucun accès Internet fixe ?",
   "Nombre de clients actifs {region.de} abonnés au mobile sans Internet fixe ?"],
  """SELECT count(*) AS nb_clients FROM (
       SELECT s.customer_id FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
         JOIN kpi.v_customers c ON c.customer_id = s.customer_id JOIN ref.regions r ON r.region_id = c.region_id
         WHERE s.status = 'active' AND p.plan_type = 'mobile' AND r.region_name = {region.sql}
       EXCEPT
       SELECT s.customer_id FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
         WHERE s.status = 'active' AND p.plan_type = 'broadband') AS x""",
  {"region": "REGION"})

t("T165", ["G098", "G097"], "transverse",
  ["Combien de clients ont, en {y}, à la fois ouvert un ticket lié au réseau et eu une facture impayée ?",
   "En {y}, combien de clients cumulent une réclamation réseau et au moins une facture impayée ?"],
  """SELECT count(*) AS nb_clients FROM (
       SELECT t.customer_id FROM support.tickets t WHERE t.category = 'network' AND t.opened_at >= {y.start} AND t.opened_at < {y.next}
       INTERSECT
       SELECT i.customer_id FROM kpi.v_invoices i WHERE i.is_unpaid AND i.billing_month >= {y.start} AND i.billing_month < {y.next}) AS x""",
  {"y": "YEAR_ACTIVITY"})

t("T166", ["G097", "G100"], "investissements",
  ["Quelles provinces ont soit reçu des investissements dans la 5G, soit des sites 5G ?",
   "Liste les provinces concernées par la 5G, que ce soit par des investissements ou par des sites déployés."],
  """SELECT r.region_name FROM network.investments inv JOIN ref.regions r ON r.region_id = inv.region_id WHERE inv.technology = '5G'
     UNION
     SELECT r.region_name FROM network.sites si JOIN ref.regions r ON r.region_id = si.region_id WHERE si.technology = '5G'
     ORDER BY region_name""")

t("T167", ["G069", "G010"], "facturation",
  ["Répartis les clients actifs {region.de} par niveau de facture mensuelle : moins de 35 dollars, de 35 à 70 dollars, plus de 70 dollars.",
   "Combien de clients actifs {region.dans} ont une facture mensuelle basse (< 35 $), moyenne (35-70 $) ou élevée (> 70 $) ?"],
  """SELECT CASE WHEN ct.monthly_charges < 35 THEN 'moins de 35' WHEN ct.monthly_charges <= 70 THEN '35 à 70' ELSE 'plus de 70' END AS niveau_facture,
       count(*) AS nb_clients
     FROM kpi.v_customers c JOIN crm.contracts ct ON ct.customer_id = c.customer_id JOIN ref.regions r ON r.region_id = c.region_id
     WHERE c.is_active AND r.region_name = {region.sql}
     GROUP BY niveau_facture ORDER BY min(ct.monthly_charges)""",
  {"region": "REGION"})

t("T168", ["G053", "G052"], "reseau",
  ["Classe les sites {region.de} en « récents » (mis en service à partir de 2020) ou « anciens », et compte-les par technologie.",
   "Par technologie, combien de sites {region.dans} sont récents (mise en service depuis 2020) et combien sont anciens ?"],
  """SELECT si.technology, CASE WHEN si.commissioning_date >= '2020-01-01' THEN 'récent' ELSE 'ancien' END AS anciennete, count(*) AS nb_sites
     FROM network.sites si JOIN ref.regions r ON r.region_id = si.region_id WHERE r.region_name = {region.sql}
     GROUP BY si.technology, anciennete ORDER BY si.technology, anciennete""",
  {"region": "REGION"})

# =============================================================================
# K. Notions définies par les règles métier (vues kpi.* et table rules.business_rules)
# =============================================================================
t("T169", ["G043", "G006"], "clients",
  ["Combien de clients dormants avons-nous {region.dans} ?",
   "Nombre de clients sous contrat mais sans consommation récente {region.dans} ?"],
  """SELECT count(*) AS nb_clients_dormants FROM kpi.v_customers c JOIN ref.regions r ON r.region_id = c.region_id
     WHERE c.is_dormant AND r.region_name = {region.sql}""",
  {"region": "REGION"})

t("T170", ["G077", "G085"], "clients",
  ["Quelle part des clients non perdus est dormante, selon le type de contrat ?",
   "Pour chaque type de contrat, quel pourcentage des clients encore sous contrat ne consomme plus rien ?"],
  """SELECT ct.contract_type, round(100.0 * count(*) FILTER (WHERE c.is_dormant) / count(*), 2) AS part_dormants_pct
     FROM kpi.v_customers c JOIN crm.contracts ct ON ct.customer_id = c.customer_id
     WHERE NOT c.is_lost GROUP BY ct.contract_type ORDER BY part_dormants_pct DESC""")

t("T171", ["G003", "G039"], "churn",
  ["Comment se répartissent les clients perdus en {y} selon le type de perte ?",
   "En {y}, combien de clients avons-nous perdus par résiliation, par inactivité et par impayés ?"],
  """SELECT l.loss_type, count(*) AS nb_clients_perdus FROM kpi.v_lost_customers l
     WHERE l.lost_date >= {y.start} AND l.lost_date < {y.next} GROUP BY l.loss_type ORDER BY nb_clients_perdus DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T172", ["G077", "G064"], "churn",
  ["Quel est le taux de churn des {band} ?",
   "Quel pourcentage des {band} avons-nous perdu ?"],
  """SELECT round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct
     FROM kpi.v_customers c WHERE c.tenure_band = {band.sql}""",
  {"band": "TENURE_BAND"})

t("T173", ["G010", "G043"], "clients",
  ["Combien de clients actifs de {seg} avons-nous {region.dans} ?",
   "Nombre de clients actifs {region.dans} dans le segment {seg} ?"],
  """SELECT count(*) AS nb_clients FROM kpi.v_customers c JOIN ref.regions r ON r.region_id = c.region_id
     WHERE c.is_active AND c.value_segment = {seg.sql} AND r.region_name = {region.sql}""",
  {"seg": "VALUE_SEGMENT", "region": "REGION"})

t("T174", ["G047", "G069"], "clients",
  ["Combien de clients actifs compte chaque segment de valeur dans chaque province ?",
   "Répartis les clients actifs de chaque province par segment de valeur (faible, moyenne, forte)."],
  """SELECT r.region_name, c.value_segment, count(*) AS nb_clients FROM kpi.v_customers c
     JOIN ref.regions r ON r.region_id = c.region_id WHERE c.is_active
     GROUP BY r.region_name, c.value_segment ORDER BY r.region_name, c.value_segment""")

t("T175", ["G034", "O006"], "support",
  ["Quel pourcentage des tickets de {y} a été traité dans les délais du SLA, selon la priorité ?",
   "Par niveau de priorité, quel est le taux de respect du SLA des tickets ouverts en {y} ?"],
  """SELECT t.priority, round(100.0 * count(*) FILTER (WHERE t.within_sla) / count(t.within_sla), 2) AS respect_sla_pct
     FROM kpi.v_tickets t WHERE t.opened_at >= {y.start} AND t.opened_at < {y.next}
     GROUP BY t.priority ORDER BY respect_sla_pct""",
  {"y": "YEAR_ACTIVITY"})

t("T176", ["G083"], "support",
  ["Quel est le taux de clients satisfaits (CSAT) selon le canal de contact en {y} ?",
   "En {y}, quelle part des tickets notés indique un client satisfait, canal par canal ?"],
  """SELECT t.channel, round(100.0 * count(*) FILTER (WHERE t.is_satisfied) / count(t.is_satisfied), 2) AS csat_pct
     FROM kpi.v_tickets t WHERE t.opened_at >= {y.start} AND t.opened_at < {y.next}
     GROUP BY t.channel ORDER BY csat_pct DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T177", ["G045", "G028"], "support",
  ["Combien de tickets {cat} ont dépassé le délai du SLA en {y} ?",
   "Nombre de réclamations {cat} hors SLA en {y} ?"],
  """SELECT count(*) AS nb_tickets_hors_sla FROM kpi.v_tickets t
     WHERE t.category = {cat.sql} AND NOT t.within_sla AND t.opened_at >= {y.start} AND t.opened_at < {y.next}""",
  {"cat": "TICKET_CAT", "y": "YEAR_ACTIVITY"})

t("T178", ["G045", "G047"], "reseau",
  ["Combien d'incidents longs chaque province a-t-elle connus en {y} ?",
   "Nombre d'incidents réseau de longue durée par province en {y}, du plus grand au plus petit."],
  """SELECT r.region_name, count(*) FILTER (WHERE i.is_long) AS nb_incidents_longs FROM kpi.v_incidents i
     JOIN ref.regions r ON r.region_id = i.region_id WHERE i.started_at >= {y.start} AND i.started_at < {y.next}
     GROUP BY r.region_name ORDER BY nb_incidents_longs DESC, r.region_name""",
  {"y": "YEAR_ACTIVITY"})

t("T179", ["G019", "G041"], "facturation",
  ["Combien de factures de {m} ont été payées en retard ?",
   "Nombre de factures du mois de {m} réglées après l'échéance ?"],
  """SELECT count(*) AS nb_factures_en_retard FROM kpi.v_invoices i WHERE i.billing_month = {m.sql} AND i.is_late""",
  {"m": "MONTH"})

t("T180", ["G041", "G069"], "facturation",
  ["Quel est l'ARPU mensuel de chaque segment de valeur en {y} ?",
   "En {y}, combien rapporte en moyenne par mois un client de chaque segment de valeur ?"],
  """SELECT c.value_segment, round(sum(rv.revenue_usd) / nullif(count(*) FILTER (WHERE rv.arpu_eligible), 0), 2) AS arpu_usd
     FROM kpi.v_customer_monthly_revenue rv JOIN kpi.v_customers c ON c.customer_id = rv.customer_id
     WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next} GROUP BY c.value_segment ORDER BY arpu_usd DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T181", ["G011"], "regles",
  ["Quelles sont les règles métier en vigueur pour {dom} ?",
   "Liste les paramètres de calcul définis pour {dom}, avec leur valeur et leur unité."],
  """SELECT br.rule_key, br.label_fr, br.value, br.unit FROM rules.business_rules br
     WHERE br.domain = {dom.sql} ORDER BY br.rule_key""",
  {"dom": "RULE_DOMAIN"})

t("T182", ["G008"], "regles",
  ["Que vaut {item} dans nos règles métier ?",
   "Donne la valeur actuelle de la règle métier fixant {item}, avec son unité."],
  """SELECT br.value, br.unit FROM rules.business_rules br WHERE br.rule_key = {item.sql}""",
  {"item": "RULE_ITEM"})

# =============================================================================
# L. Requêtes très complexes (CTE en chaîne, fenêtres, sous-requêtes, LATERAL, ROLLUP)
# =============================================================================
t("T183", ["G077", "G082"], "churn",
  ["Pour chaque trimestre d'arrivée en {y}, quelle part des nouveaux clients était encore là 3, 6 et 12 mois après son arrivée ?",
   "Analyse de cohortes : pour les clients arrivés en {y}, donne par trimestre d'arrivée le taux de rétention à 3, 6 et 12 mois."],
  """WITH ref AS (SELECT reference_date FROM rules.v_current),
     cohorte AS (SELECT c.customer_id, date_trunc('quarter', c.signup_date)::date AS trimestre, c.signup_date, c.lost_date
                 FROM kpi.v_customers c WHERE c.signup_date >= {y.start} AND c.signup_date < {y.next})
     SELECT co.trimestre, count(*) AS nb_clients,
       CASE WHEN max(co.signup_date) + interval '3 months' <= (SELECT reference_date FROM ref)
            THEN round(100.0 * count(*) FILTER (WHERE co.lost_date IS NULL OR co.lost_date > co.signup_date + interval '3 months') / count(*), 2) END AS retention_3_mois_pct,
       CASE WHEN max(co.signup_date) + interval '6 months' <= (SELECT reference_date FROM ref)
            THEN round(100.0 * count(*) FILTER (WHERE co.lost_date IS NULL OR co.lost_date > co.signup_date + interval '6 months') / count(*), 2) END AS retention_6_mois_pct,
       CASE WHEN max(co.signup_date) + interval '12 months' <= (SELECT reference_date FROM ref)
            THEN round(100.0 * count(*) FILTER (WHERE co.lost_date IS NULL OR co.lost_date > co.signup_date + interval '12 months') / count(*), 2) END AS retention_12_mois_pct
     FROM cohorte co GROUP BY co.trimestre ORDER BY co.trimestre""",
  {"y": "YEAR_ACTIVITY"})

t("T184", ["G078", "G087"], "churn",
  ["Pour chaque mois de {y}, donne le nombre de clients perdus, le taux de churn mensuel et sa moyenne mobile sur 3 mois.",
   "Calcule le churn mensuel de {y} avec une moyenne glissante sur trois mois."],
  """WITH r AS (SELECT churn_rate_base FROM rules.v_current),
     mois AS (SELECT generate_series({y.start}::date, {y.end}::date, interval '1 month')::date AS mois),
     base AS (SELECT m.mois, count(*) AS clients_base,
                count(*) FILTER (WHERE c.lost_date >= m.mois AND c.lost_date < m.mois + interval '1 month') AS clients_perdus
              FROM mois m CROSS JOIN r
              JOIN kpi.v_customers c ON c.signup_date < m.mois + interval '1 month'
               AND (c.lost_date IS NULL OR c.lost_date >= m.mois)
               AND (r.churn_rate_base = 'present_during_period' OR c.signup_date < m.mois)
              GROUP BY m.mois)
     SELECT mois, clients_perdus, round(100.0 * clients_perdus / clients_base, 3) AS taux_churn_pct,
       round(avg(100.0 * clients_perdus / clients_base) OVER (ORDER BY mois ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 3) AS moyenne_mobile_3_mois_pct
     FROM base ORDER BY mois""",
  {"y": "YEAR_ACTIVITY"})

t("T185", ["G093", "G092", "G080"], "forfaits",
  ["Pour chaque province, quel forfait {pt} rapporte le plus au prix catalogue parmi les abonnements actifs des clients actifs, et quelle part du revenu catalogue {pt} de la province représente-t-il ?",
   "Province par province, donne le forfait {pt} le plus rémunérateur au prix catalogue et sa part du revenu catalogue de la province."],
  """WITH revenu AS (SELECT c.region_id, p.plan_name, sum(p.monthly_price_usd) AS revenu_mensuel
                  FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
                  JOIN kpi.v_customers c ON c.customer_id = s.customer_id
                  WHERE s.status = 'active' AND c.is_active AND p.plan_type = {pt.sql} GROUP BY c.region_id, p.plan_name),
     classement AS (SELECT region_id, plan_name, revenu_mensuel,
                      row_number() OVER (PARTITION BY region_id ORDER BY revenu_mensuel DESC, plan_name) AS rang,
                      sum(revenu_mensuel) OVER (PARTITION BY region_id) AS revenu_province
                    FROM revenu)
     SELECT r.region_name, k.plan_name, k.revenu_mensuel AS revenu_mensuel_usd, round(100.0 * k.revenu_mensuel / k.revenu_province, 2) AS part_pct
     FROM classement k JOIN ref.regions r ON r.region_id = k.region_id WHERE k.rang = 1 ORDER BY part_pct DESC, r.region_name""",
  {"pt": "PLAN_TYPE"})

t("T186", ["G087", "G094", "O020"], "transverse",
  ["Combien de clients actifs ont vu leur consommation data baisser de plus de {pct} % entre le {q.court} et le trimestre suivant, tout en ouvrant au moins un ticket sur ces six mois, par type d'accès Internet ?",
   "Par type d'accès Internet, combien de clients actifs cumulent une chute de plus de {pct} % de leur data du {q.court} au trimestre suivant et un contact avec le support sur la période ?"],
  """WITH conso AS (SELECT u.customer_id,
                  sum(u.data_gb) FILTER (WHERE u.usage_month >= {q.start} AND u.usage_month < {q.next}) AS data_t1,
                  sum(u.data_gb) FILTER (WHERE u.usage_month >= {q.next} AND u.usage_month < {q.next}::date + interval '3 months') AS data_t2
                FROM usage.monthly_usage u GROUP BY u.customer_id)
     SELECT cs.internet_service, count(*) AS nb_clients
     FROM conso co JOIN kpi.v_customers c ON c.customer_id = co.customer_id
     JOIN crm.customer_services cs ON cs.customer_id = co.customer_id
     WHERE c.is_active AND co.data_t1 > 0 AND co.data_t2 < co.data_t1 * (1 - {pct.sql} / 100.0)
       AND EXISTS (SELECT 1 FROM support.tickets t WHERE t.customer_id = co.customer_id
                   AND t.opened_at >= {q.start} AND t.opened_at < {q.next}::date + interval '3 months')
     GROUP BY cs.internet_service ORDER BY nb_clients DESC, cs.internet_service""",
  {"pct": "PCT_DROP", "q": "QUARTER"})

t("T187", ["G030", "G040", "G089"], "facturation",
  ["Quels sont les {n} clients qui ont enchaîné le plus de mois consécutifs avec une facture en retard ou impayée en {y}, avec le début et la fin de cette série ?",
   "Donne les {n} plus longues séries de mois consécutifs d'incidents de paiement en {y}, client par client."],
  """WITH incidents AS (SELECT i.customer_id, i.billing_month,
                       (extract(year FROM i.billing_month) * 12 + extract(month FROM i.billing_month))::int
                         - row_number() OVER (PARTITION BY i.customer_id ORDER BY i.billing_month)::int AS serie
                     FROM kpi.v_invoices i
                     WHERE (i.is_late OR i.is_unpaid) AND i.billing_month >= {y.start} AND i.billing_month < {y.next}),
     series AS (SELECT customer_id, serie, count(*) AS nb_mois, min(billing_month) AS debut, max(billing_month) AS fin
                FROM incidents GROUP BY customer_id, serie),
     meilleure AS (SELECT customer_id, nb_mois, debut, fin,
                     row_number() OVER (PARTITION BY customer_id ORDER BY nb_mois DESC, debut) AS rang FROM series)
     SELECT customer_id, nb_mois, debut, fin FROM meilleure WHERE rang = 1
     ORDER BY nb_mois DESC, customer_id LIMIT {n.sql}""",
  {"n": "TOP_N", "y": "YEAR_ACTIVITY"})

t("T188", ["G089", "G091", "G077"], "transverse",
  ["Pour chaque province en {y}, donne son ARPU, son taux de churn, son rang sur chacun et l'écart entre les deux rangs.",
   "Classe les provinces en {y} à la fois par ARPU et par taux de churn, et montre l'écart de rang."],
  """WITH arpu AS (SELECT c.region_id, round(sum(rv.revenue_usd) / nullif(count(*) FILTER (WHERE rv.arpu_eligible), 0), 2) AS arpu_usd
                 FROM kpi.v_customer_monthly_revenue rv JOIN kpi.v_customers c ON c.customer_id = rv.customer_id
                 WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next} GROUP BY c.region_id),
     churn AS (SELECT b.region_id, round(100.0 * count(*) FILTER (WHERE b.is_lost_in_period) / count(*), 2) AS taux_churn_pct
               FROM kpi.v_churn_base b WHERE b.period_year = {y} GROUP BY b.region_id)
     SELECT r.region_name, a.arpu_usd, ch.taux_churn_pct,
       rank() OVER (ORDER BY a.arpu_usd DESC) AS rang_arpu,
       rank() OVER (ORDER BY ch.taux_churn_pct DESC) AS rang_churn,
       rank() OVER (ORDER BY a.arpu_usd DESC) - rank() OVER (ORDER BY ch.taux_churn_pct DESC) AS ecart_rang
     FROM arpu a JOIN churn ch ON ch.region_id = a.region_id JOIN ref.regions r ON r.region_id = a.region_id
     ORDER BY rang_arpu, r.region_name""",
  {"y": "YEAR_ACTIVITY"})

t("T189", ["G092", "G088"], "facturation",
  ["En {y}, combien de clients suffisent à faire {pct} % du chiffre d'affaires, et quelle part des clients facturés représentent-ils ?",
   "Analyse de Pareto {y} : quel est le plus petit nombre de clients qui génère {pct} % du chiffre d'affaires ?"],
  """WITH ca AS (SELECT rv.customer_id, sum(rv.revenue_usd) AS ca FROM kpi.v_customer_monthly_revenue rv
               WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next} GROUP BY rv.customer_id),
     cumul AS (SELECT customer_id, ca, sum(ca) OVER (ORDER BY ca DESC, customer_id) AS ca_cumule,
                 sum(ca) OVER () AS ca_total, count(*) OVER () AS nb_total FROM ca)
     SELECT count(*) AS nb_clients, round(100.0 * count(*) / max(nb_total), 2) AS part_clients_pct
     FROM cumul WHERE ca_cumule - ca < {pct.sql} / 100.0 * ca_total""",
  {"y": "YEAR_ACTIVITY", "pct": "PARETO"})

t("T190", ["G034", "G083", "O026"], "support",
  ["En {y}, pour les catégories de tickets plus nombreuses que la moyenne, donne le délai de résolution médian, le 90e centile et le taux de respect du SLA.",
   "Pour les catégories de réclamations au volume supérieur à la moyenne en {y}, quels sont la médiane et le 90e centile du délai de résolution, et le respect du SLA ?"],
  """WITH t AS (SELECT * FROM kpi.v_tickets WHERE opened_at >= {y.start} AND opened_at < {y.next}),
     volume AS (SELECT category, count(*) AS nb FROM t GROUP BY category)
     SELECT t.category, count(*) AS nb_tickets,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY t.resolution_hours)::numeric, 1) AS delai_median_heures,
       round(percentile_cont(0.9) WITHIN GROUP (ORDER BY t.resolution_hours)::numeric, 1) AS delai_p90_heures,
       round(100.0 * count(*) FILTER (WHERE t.within_sla) / nullif(count(t.within_sla), 0), 2) AS respect_sla_pct
     FROM t WHERE t.category IN (SELECT category FROM volume WHERE nb > (SELECT avg(nb) FROM volume))
     GROUP BY t.category ORDER BY nb_tickets DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T191", ["G087", "G077", "O020"], "churn",
  ["Parmi les clients perdus en {y}, combien avaient vu leur consommation data baisser sur leurs 3 derniers mois par rapport aux 3 mois précédents, par type de contrat ?",
   "Signaux avant départ : pour les clients perdus en {y}, quelle part consommait moins de data sur ses 3 derniers mois que sur les 3 mois d'avant, selon le contrat ?"],
  """WITH perdus AS (SELECT c.customer_id, c.lost_date FROM kpi.v_customers c WHERE c.lost_date >= {y.start} AND c.lost_date < {y.next}),
     conso AS (SELECT p.customer_id, u.data_gb, row_number() OVER (PARTITION BY p.customer_id ORDER BY u.usage_month DESC) AS rang
               FROM perdus p JOIN usage.monthly_usage u ON u.customer_id = p.customer_id AND u.usage_month < date_trunc('month', p.lost_date)),
     comparaison AS (SELECT customer_id, avg(data_gb) FILTER (WHERE rang <= 3) AS data_recente,
                       avg(data_gb) FILTER (WHERE rang BETWEEN 4 AND 6) AS data_avant
                     FROM conso WHERE rang <= 6 GROUP BY customer_id HAVING count(*) = 6)
     SELECT ct.contract_type, count(*) AS nb_clients_perdus,
       count(*) FILTER (WHERE co.data_recente < co.data_avant) AS nb_en_baisse,
       round(100.0 * count(*) FILTER (WHERE co.data_recente < co.data_avant) / count(*), 2) AS part_en_baisse_pct
     FROM comparaison co JOIN crm.contracts ct ON ct.customer_id = co.customer_id
     GROUP BY ct.contract_type ORDER BY part_en_baisse_pct DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T192", ["G045", "G056", "O004"], "transverse",
  ["Pour chaque province en {y}, compare les incidents pour 100 sites et les tickets réseau pour 1 000 clients actifs, et signale celles qui dépassent la moyenne sur les deux.",
   "En {y}, quelles provinces cumulent plus d'incidents par site et plus de réclamations réseau par client que la moyenne ? Donne les deux indicateurs pour chaque province."],
  """WITH inc AS (SELECT i.region_id, count(*) AS nb_incidents FROM kpi.v_incidents i
                WHERE i.started_at >= {y.start} AND i.started_at < {y.next} GROUP BY i.region_id),
     sites AS (SELECT si.region_id, count(*) AS nb_sites FROM network.sites si WHERE si.status <> 'decommissioned' GROUP BY si.region_id),
     tickets AS (SELECT c.region_id, count(*) AS nb_tickets FROM support.tickets t JOIN kpi.v_customers c ON c.customer_id = t.customer_id
                 WHERE t.category = 'network' AND t.opened_at >= {y.start} AND t.opened_at < {y.next} GROUP BY c.region_id),
     clients AS (SELECT region_id, count(*) FILTER (WHERE is_active) AS nb_actifs FROM kpi.v_customers GROUP BY region_id),
     indicateurs AS (SELECT r.region_name, round(100.0 * inc.nb_incidents / sites.nb_sites, 1) AS incidents_pour_100_sites,
                       round(1000.0 * tickets.nb_tickets / clients.nb_actifs, 1) AS tickets_reseau_pour_1000_clients
                     FROM ref.regions r JOIN inc ON inc.region_id = r.region_id JOIN sites ON sites.region_id = r.region_id
                     JOIN tickets ON tickets.region_id = r.region_id JOIN clients ON clients.region_id = r.region_id)
     SELECT region_name, incidents_pour_100_sites, tickets_reseau_pour_1000_clients,
       (incidents_pour_100_sites > avg(incidents_pour_100_sites) OVER ()
        AND tickets_reseau_pour_1000_clients > avg(tickets_reseau_pour_1000_clients) OVER ()) AS double_alerte
     FROM indicateurs ORDER BY double_alerte DESC, region_name""",
  {"y": "YEAR_ACTIVITY"})

t("T193", ["G038", "G091"], "facturation",
  ["Donne le chiffre d'affaires {y} par province et par type d'accès Internet, avec le sous-total de chaque province et le total général.",
   "Chiffre d'affaires {y} ventilé par province puis par accès Internet, avec sous-totaux et total."],
  """SELECT coalesce(r.region_name, 'Total') AS province, coalesce(cs.internet_service, 'Tous') AS acces_internet,
       sum(rv.revenue_usd) AS chiffre_affaires_usd
     FROM kpi.v_customer_monthly_revenue rv JOIN kpi.v_customers c ON c.customer_id = rv.customer_id
     JOIN ref.regions r ON r.region_id = c.region_id JOIN crm.customer_services cs ON cs.customer_id = rv.customer_id
     WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next}
     GROUP BY ROLLUP (r.region_name, cs.internet_service)
     ORDER BY r.region_name NULLS LAST, cs.internet_service NULLS LAST""",
  {"y": "YEAR_ACTIVITY"})

t("T194", ["G069", "G077", "G085"], "churn",
  ["Pour chaque combinaison de segment de valeur et de tranche d'ancienneté, donne le nombre de clients, le taux de churn et son rapport au taux global.",
   "Quels segments (valeur × ancienneté) surperforment ou sous-performent en churn par rapport à la moyenne ? Donne le taux et le lift de chacun."],
  """WITH global AS (SELECT 100.0 * count(*) FILTER (WHERE is_lost) / count(*) AS taux FROM kpi.v_customers)
     SELECT c.value_segment, c.tenure_band, count(*) AS nb_clients,
       round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct,
       round((100.0 * count(*) FILTER (WHERE c.is_lost) / count(*)) / g.taux, 2) AS lift
     FROM kpi.v_customers c CROSS JOIN global g
     GROUP BY c.value_segment, c.tenure_band, g.taux ORDER BY lift DESC, c.value_segment, c.tenure_band""")

t("T195", ["G082", "G054"], "investissements",
  ["Pour chaque province, en quelle année l'investissement réseau cumulé depuis 2020 a-t-il dépassé {amount} dollars pour la première fois ?",
   "Année de franchissement des {amount} dollars d'investissement réseau cumulé, province par province."],
  """WITH annuel AS (SELECT inv.region_id, extract(year FROM inv.investment_date)::int AS annee, sum(inv.amount_usd) AS montant
                   FROM network.investments inv GROUP BY inv.region_id, annee),
     cumul AS (SELECT region_id, annee, sum(montant) OVER (PARTITION BY region_id ORDER BY annee) AS cumul_usd FROM annuel)
     SELECT r.region_name, min(cu.annee) AS annee_franchissement, min(cu.cumul_usd) AS cumul_cette_annee_usd
     FROM cumul cu JOIN ref.regions r ON r.region_id = cu.region_id
     WHERE cu.cumul_usd > {amount.sql} GROUP BY r.region_name ORDER BY annee_franchissement, r.region_name""",
  {"amount": "INV_CUMUL"})

t("T196", ["O016", "O023", "G041"], "transverse",
  ["Les clients actifs qui cumulent un forfait 5G et la fibre ont-ils un ARPU plus élevé en {y} ? Compare-les aux autres clients actifs, par province, pour les provinces qui en comptent au moins {k}.",
   "ARPU {y} des clients actifs convergents (5G + fibre) contre celui des autres clients actifs, dans les provinces ayant au moins {k} clients convergents."],
  """WITH convergents AS (SELECT s.customer_id FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
                        WHERE s.status = 'active' GROUP BY s.customer_id
                        HAVING bool_or(p.technology = '5G') AND bool_or(p.technology = 'Fiber optic'))
     SELECT r.region_name, count(DISTINCT rv.customer_id) FILTER (WHERE cv.customer_id IS NOT NULL) AS nb_convergents,
       round(sum(rv.revenue_usd) FILTER (WHERE cv.customer_id IS NOT NULL)
             / nullif(count(*) FILTER (WHERE rv.arpu_eligible AND cv.customer_id IS NOT NULL), 0), 2) AS arpu_convergents_usd,
       round(sum(rv.revenue_usd) FILTER (WHERE cv.customer_id IS NULL)
             / nullif(count(*) FILTER (WHERE rv.arpu_eligible AND cv.customer_id IS NULL), 0), 2) AS arpu_autres_usd
     FROM kpi.v_customer_monthly_revenue rv JOIN kpi.v_customers c ON c.customer_id = rv.customer_id AND c.is_active
     JOIN ref.regions r ON r.region_id = c.region_id LEFT JOIN convergents cv ON cv.customer_id = rv.customer_id
     WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next}
     GROUP BY r.region_name HAVING count(DISTINCT rv.customer_id) FILTER (WHERE cv.customer_id IS NOT NULL) >= {k.sql}
     ORDER BY nb_convergents DESC, r.region_name""",
  {"y": "YEAR_ACTIVITY", "k": "N_CONVERGENT"})

t("T197", ["G055", "G003", "G082"], "clients",
  ["Pour chaque mois de {y}, donne les clients gagnés, les clients perdus, le solde net et la taille de la base en fin de mois.",
   "Mois par mois en {y}, quels sont les gains, les pertes, le solde net et l'évolution du nombre de clients ?"],
  """WITH mois AS (SELECT generate_series({y.start}::date, {y.end}::date, interval '1 month')::date AS mois),
     gains AS (SELECT date_trunc('month', signup_date)::date AS mois, count(*) AS nb FROM kpi.v_customers GROUP BY 1),
     pertes AS (SELECT date_trunc('month', lost_date)::date AS mois, count(*) AS nb FROM kpi.v_lost_customers GROUP BY 1),
     base_debut AS (SELECT count(*) AS clients FROM kpi.v_customers c
                    WHERE c.signup_date < {y.start} AND (c.lost_date IS NULL OR c.lost_date >= {y.start}))
     SELECT m.mois, coalesce(g.nb, 0) AS clients_gagnes, coalesce(p.nb, 0) AS clients_perdus,
       coalesce(g.nb, 0) - coalesce(p.nb, 0) AS solde_net,
       b.clients + sum(coalesce(g.nb, 0) - coalesce(p.nb, 0)) OVER (ORDER BY m.mois) AS base_fin_de_mois
     FROM mois m CROSS JOIN base_debut b LEFT JOIN gains g ON g.mois = m.mois LEFT JOIN pertes p ON p.mois = m.mois
     ORDER BY m.mois""",
  {"y": "YEAR_ACTIVITY"})

t("T198", ["G088", "G092", "O009"], "usage",
  ["Combien de clients font partie des {pct} % plus gros consommateurs de data en {y} tout en étant dans la moitié des clients qui rapportent le moins, par type d'accès Internet ?",
   "Gros consommateurs peu rentables : en {y}, combien de clients sont dans le top {pct} % en data mais dans la moitié inférieure en chiffre d'affaires, selon l'accès Internet ?"],
  """WITH conso AS (SELECT u.customer_id, sum(u.data_gb) AS data_go FROM usage.monthly_usage u
                  WHERE u.usage_month >= {y.start} AND u.usage_month < {y.next} GROUP BY u.customer_id),
     ca AS (SELECT rv.customer_id, sum(rv.revenue_usd) AS ca FROM kpi.v_customer_monthly_revenue rv
            WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next} GROUP BY rv.customer_id),
     rangs AS (SELECT co.customer_id, percent_rank() OVER (ORDER BY co.data_go DESC) AS rang_conso,
                 ntile(2) OVER (ORDER BY ca.ca, co.customer_id) AS moitie_ca
               FROM conso co JOIN ca ON ca.customer_id = co.customer_id)
     SELECT cs.internet_service, count(*) AS nb_clients FROM rangs ra JOIN crm.customer_services cs ON cs.customer_id = ra.customer_id
     WHERE ra.rang_conso < {pct.sql} / 100.0 AND ra.moitie_ca = 1
     GROUP BY cs.internet_service ORDER BY nb_clients DESC, cs.internet_service""",
  {"y": "YEAR_ACTIVITY", "pct": "HEAVY_PCT"})

t("T199", ["G042", "G084", "G049"], "forfaits",
  ["Pour chaque mois de {y}, quel forfait a enregistré le plus de nouveaux abonnements, combien, et avec quelle évolution par rapport au mois précédent pour ce forfait ?",
   "Mois par mois en {y}, donne le forfait le plus souscrit, son nombre de souscriptions et l'écart avec le mois d'avant."],
  """WITH souscriptions AS (SELECT date_trunc('month', s.start_date)::date AS mois, p.plan_name, count(*) AS nb
                          FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id
                          WHERE s.start_date >= {y.start}::date - interval '1 month' AND s.start_date < {y.next}
                          GROUP BY 1, p.plan_name),
     evolution AS (SELECT mois, plan_name, nb, nb - lag(nb) OVER (PARTITION BY plan_name ORDER BY mois) AS evolution,
                     row_number() OVER (PARTITION BY mois ORDER BY nb DESC, plan_name) AS rang FROM souscriptions)
     SELECT mois, plan_name, nb AS nouveaux_abonnements, evolution FROM evolution
     WHERE rang = 1 AND mois >= {y.start} ORDER BY mois""",
  {"y": "YEAR_ACTIVITY"})

t("T200", ["G030", "G098"], "facturation",
  ["Par mode de paiement, combien de clients ont payé toutes leurs factures à temps au premier semestre {y}, puis ont eu au moins une facture en retard ou impayée au second semestre ?",
   "Dégradation du comportement de paiement en {y} : nombre de clients irréprochables au 1er semestre mais en incident de paiement au 2nd, par mode de paiement."],
  """WITH s1 AS (SELECT i.customer_id FROM kpi.v_invoices i
               WHERE i.billing_month >= {y.start} AND i.billing_month < {y.start}::date + interval '6 months'
               GROUP BY i.customer_id HAVING bool_and(i.payment_state = 'paid_on_time')),
     s2 AS (SELECT DISTINCT i.customer_id FROM kpi.v_invoices i
            WHERE i.billing_month >= {y.start}::date + interval '6 months' AND i.billing_month < {y.next} AND (i.is_late OR i.is_unpaid))
     SELECT ct.payment_method, count(*) AS nb_clients FROM s1 JOIN s2 ON s2.customer_id = s1.customer_id
     JOIN crm.contracts ct ON ct.customer_id = s1.customer_id GROUP BY ct.payment_method ORDER BY nb_clients DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T201", ["G069", "G083", "O020"], "support",
  ["Parmi les clients ayant noté au moins deux tickets, quelle part a donné une note plus basse au dernier qu'au premier, et quel est le taux de churn de ce groupe comparé aux autres ?",
   "La baisse de satisfaction annonce-t-elle le départ ? Compare le churn des clients dont la note a baissé entre leur premier et leur dernier ticket noté avec celui des autres."],
  """WITH notes AS (SELECT t.customer_id, first_value(t.satisfaction_score) OVER w AS premiere_note,
                  last_value(t.satisfaction_score) OVER w AS derniere_note, count(*) OVER (PARTITION BY t.customer_id) AS nb_notes
                FROM support.tickets t WHERE t.satisfaction_score IS NOT NULL
                WINDOW w AS (PARTITION BY t.customer_id ORDER BY t.opened_at, t.ticket_id ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)),
     clients AS (SELECT DISTINCT customer_id, derniere_note < premiere_note AS note_en_baisse FROM notes WHERE nb_notes >= 2)
     SELECT cl.note_en_baisse, count(*) AS nb_clients, round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS part_pct,
       round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct
     FROM clients cl JOIN kpi.v_customers c ON c.customer_id = cl.customer_id
     GROUP BY cl.note_en_baisse ORDER BY cl.note_en_baisse""")

t("T202", ["G089", "O004", "G045"], "reseau",
  ["En {y}, combien de sites ont eu des incidents pendant au moins {k} mois différents, combien de clients ont-ils touchés et sur combien de mois en moyenne, par technologie ?",
   "Sites à incidents récurrents ({k} mois ou plus en {y}) : nombre de sites, clients impactés et mois moyens touchés, technologie par technologie."],
  """WITH recurrents AS (SELECT i.site_id, count(DISTINCT date_trunc('month', i.started_at)) AS nb_mois,
                         sum(i.customers_impacted) AS clients_impactes
                       FROM kpi.v_incidents i WHERE i.started_at >= {y.start} AND i.started_at < {y.next}
                       GROUP BY i.site_id HAVING count(DISTINCT date_trunc('month', i.started_at)) >= {k.sql})
     SELECT si.technology, count(*) AS nb_sites_recurrents, sum(re.clients_impactes) AS clients_impactes,
       round(avg(re.nb_mois), 1) AS mois_moyens_avec_incident
     FROM recurrents re JOIN network.sites si ON si.site_id = re.site_id
     GROUP BY si.technology ORDER BY nb_sites_recurrents DESC, si.technology""",
  {"y": "YEAR_ACTIVITY", "k": "MONTHS_K"})

t("T203", ["G063", "G045"], "reseau",
  ["Pour chaque province, donne les {n} derniers incidents {sev} avec leur site, leur date de début et leur durée en heures.",
   "Province par province, quels sont les {n} incidents {sev} les plus récents, avec site et durée ?"],
  """SELECT r.region_name, x.site_code, x.started_at, x.duration_hours FROM ref.regions r
     CROSS JOIN LATERAL (SELECT si.site_code, i.started_at, i.duration_hours, i.incident_id
                         FROM kpi.v_incidents i JOIN network.sites si ON si.site_id = i.site_id
                         WHERE i.region_id = r.region_id AND i.severity = {sev.sql}
                         ORDER BY i.started_at DESC, i.incident_id DESC LIMIT {n.sql}) AS x
     ORDER BY r.region_name, x.started_at DESC, x.incident_id DESC""",
  {"n": "TOP_N", "sev": "SEVERITY"})

t("T204", ["G016", "G064"], "churn",
  ["Pour les clients perdus en {y}, quel chiffre d'affaires ont-ils généré en moyenne depuis 2024 et pendant combien de mois ont-ils été facturés, selon le type de contrat ?",
   "Valeur des clients perdus en {y} : chiffre d'affaires moyen et nombre moyen de mois facturés par client, par type de contrat."],
  """WITH perdus AS MATERIALIZED (SELECT l.customer_id FROM kpi.v_lost_customers l
                                  WHERE l.lost_date >= {y.start} AND l.lost_date < {y.next})
     SELECT ct.contract_type, count(DISTINCT p.customer_id) AS nb_clients_perdus,
       round(sum(rv.revenue_usd) / count(DISTINCT p.customer_id), 2) AS ca_moyen_usd,
       round(count(*)::numeric / count(DISTINCT p.customer_id), 1) AS mois_factures_moyens
     FROM perdus p JOIN crm.contracts ct ON ct.customer_id = p.customer_id
     JOIN kpi.v_customer_monthly_revenue rv ON rv.customer_id = p.customer_id
     GROUP BY ct.contract_type ORDER BY ca_moyen_usd DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T205", ["G094", "G096", "G100"], "transverse",
  ["Combien de clients actifs {region.de} ont ouvert un ticket réseau en {y}, n'ont jamais eu de facture impayée, et vivent dans une province dont le nombre d'incidents par site dépasse la moyenne nationale ?",
   "Clients actifs {region.de} à fidéliser en priorité : ticket réseau en {y}, aucune facture impayée, province plus exposée aux incidents que la moyenne. Combien sont-ils ?"],
  """SELECT count(*) AS nb_clients FROM (
       SELECT t.customer_id FROM support.tickets t JOIN kpi.v_customers c ON c.customer_id = t.customer_id
       JOIN ref.regions r ON r.region_id = c.region_id
       WHERE r.region_name = {region.sql} AND c.is_active AND t.category = 'network' AND t.opened_at >= {y.start} AND t.opened_at < {y.next}
       INTERSECT
       SELECT c.customer_id FROM kpi.v_customers c WHERE c.region_id IN (
         SELECT si.region_id FROM network.sites si LEFT JOIN kpi.v_incidents i ON i.site_id = si.site_id
           AND i.started_at >= {y.start} AND i.started_at < {y.next}
         GROUP BY si.region_id
         HAVING count(i.incident_id)::numeric / count(DISTINCT si.site_id) >
                (SELECT count(*)::numeric FROM kpi.v_incidents WHERE started_at >= {y.start} AND started_at < {y.next})
                / (SELECT count(*) FROM network.sites))
       EXCEPT
       SELECT i.customer_id FROM kpi.v_invoices i WHERE i.is_unpaid) AS x""",
  {"region": "REGION", "y": "YEAR_ACTIVITY"})

t("T206", ["G084", "G053"], "usage",
  ["Pour chaque type d'accès Internet, donne la consommation data mensuelle moyenne de chaque mois de {y}, sa variation par rapport au mois précédent et le mois du pic.",
   "Mois par mois en {y} et par accès Internet : data moyenne, évolution mensuelle et repérage du mois record."],
  """WITH m AS (SELECT cs.internet_service, u.usage_month, avg(u.data_gb) AS data_moyenne
              FROM usage.monthly_usage u JOIN crm.customer_services cs ON cs.customer_id = u.customer_id
              WHERE u.usage_month >= {y.start} AND u.usage_month < {y.next} GROUP BY cs.internet_service, u.usage_month)
     SELECT internet_service, usage_month, round(data_moyenne, 2) AS data_moyenne_go,
       round(100.0 * (data_moyenne - lag(data_moyenne) OVER w) / lag(data_moyenne) OVER w, 2) AS variation_pct,
       data_moyenne = max(data_moyenne) OVER (PARTITION BY internet_service) AS mois_du_pic
     FROM m WINDOW w AS (PARTITION BY internet_service ORDER BY usage_month)
     ORDER BY internet_service, usage_month""",
  {"y": "YEAR_ACTIVITY"})

t("T207", ["G088", "G092"], "facturation",
  ["En {y}, quelle part du chiffre d'affaires de chaque province vient de ses 10 % de clients qui rapportent le plus ?",
   "Concentration du chiffre d'affaires {y} : part réalisée par le premier décile de clients, province par province."],
  """WITH ca AS (SELECT c.region_id, rv.customer_id, sum(rv.revenue_usd) AS ca
               FROM kpi.v_customer_monthly_revenue rv JOIN kpi.v_customers c ON c.customer_id = rv.customer_id
               WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next} GROUP BY c.region_id, rv.customer_id),
     deciles AS (SELECT region_id, ca, ntile(10) OVER (PARTITION BY region_id ORDER BY ca DESC, customer_id) AS decile FROM ca)
     SELECT r.region_name, round(100.0 * sum(d.ca) FILTER (WHERE d.decile = 1) / sum(d.ca), 2) AS part_top_10_pct
     FROM deciles d JOIN ref.regions r ON r.region_id = d.region_id
     GROUP BY r.region_name ORDER BY part_top_10_pct DESC, r.region_name""",
  {"y": "YEAR_ACTIVITY"})

t("T208", ["G091", "G056", "G092"], "transverse",
  ["Pour chaque province en {y}, donne le nombre de clients actifs, le chiffre d'affaires, l'ARPU, le taux de churn, le taux de factures en retard, la satisfaction moyenne et le nombre d'incidents longs.",
   "Tableau de bord {y} par province : clients actifs, chiffre d'affaires, ARPU, churn, retards de paiement, satisfaction et incidents longs."],
  """WITH clients AS (SELECT region_id, count(*) FILTER (WHERE is_active) AS clients_actifs FROM kpi.v_customers GROUP BY region_id),
     ca AS (SELECT c.region_id, sum(rv.revenue_usd) AS ca,
              round(sum(rv.revenue_usd) / nullif(count(*) FILTER (WHERE rv.arpu_eligible), 0), 2) AS arpu
            FROM kpi.v_customer_monthly_revenue rv JOIN kpi.v_customers c ON c.customer_id = rv.customer_id
            WHERE rv.revenue_month >= {y.start} AND rv.revenue_month < {y.next} GROUP BY c.region_id),
     churn AS (SELECT region_id, round(100.0 * count(*) FILTER (WHERE is_lost_in_period) / count(*), 2) AS taux_churn_pct
               FROM kpi.v_churn_base WHERE period_year = {y} GROUP BY region_id),
     retards AS (SELECT c.region_id, round(100.0 * count(*) FILTER (WHERE i.is_late) / count(*), 2) AS taux_retard_pct
                 FROM kpi.v_invoices i JOIN kpi.v_customers c ON c.customer_id = i.customer_id
                 WHERE i.billing_month >= {y.start} AND i.billing_month < {y.next} GROUP BY c.region_id),
     satisfaction AS (SELECT c.region_id, round(avg(t.satisfaction_score), 2) AS satisfaction
                      FROM support.tickets t JOIN kpi.v_customers c ON c.customer_id = t.customer_id
                      WHERE t.opened_at >= {y.start} AND t.opened_at < {y.next} GROUP BY c.region_id),
     incidents AS (SELECT region_id, count(*) FILTER (WHERE is_long) AS incidents_longs FROM kpi.v_incidents
                   WHERE started_at >= {y.start} AND started_at < {y.next} GROUP BY region_id)
     SELECT r.region_name, cl.clients_actifs, ca.ca AS chiffre_affaires_usd, ca.arpu AS arpu_usd, ch.taux_churn_pct,
       re.taux_retard_pct, sa.satisfaction AS satisfaction_moyenne, coalesce(inc.incidents_longs, 0) AS incidents_longs
     FROM ref.regions r JOIN clients cl ON cl.region_id = r.region_id JOIN ca ON ca.region_id = r.region_id
     JOIN churn ch ON ch.region_id = r.region_id JOIN retards re ON re.region_id = r.region_id
     LEFT JOIN satisfaction sa ON sa.region_id = r.region_id LEFT JOIN incidents inc ON inc.region_id = r.region_id
     ORDER BY chiffre_affaires_usd DESC""",
  {"y": "YEAR_ACTIVITY"})

t("T209", ["G093", "G077", "G075"], "forfaits",
  ["Parmi les forfaits ayant compté au moins {k} abonnés, lesquels ont le taux de churn le plus élevé ? Donne leur rang au sein de chaque type de forfait.",
   "Taux de churn des abonnés de chaque forfait (au moins {k} abonnés), classé à l'intérieur de chaque type de forfait."],
  """WITH abonnes AS (SELECT DISTINCT s.customer_id, p.plan_name, p.plan_type
                    FROM crm.subscriptions s JOIN catalog.plans p ON p.plan_id = s.plan_id)
     SELECT a.plan_type, a.plan_name, count(*) AS nb_abonnes,
       round(100.0 * count(*) FILTER (WHERE c.is_lost) / count(*), 2) AS taux_churn_pct,
       rank() OVER (PARTITION BY a.plan_type ORDER BY 1.0 * count(*) FILTER (WHERE c.is_lost) / count(*) DESC) AS rang
     FROM abonnes a JOIN kpi.v_customers c ON c.customer_id = a.customer_id
     GROUP BY a.plan_type, a.plan_name HAVING count(*) >= {k.sql}
     ORDER BY a.plan_type, rang, a.plan_name""",
  {"k": "N_SUBS_PLAN"})
