# Base télécom de démonstration

Instance PostgreSQL 19 dédiée au projet, sur `localhost:5433`, base `telecom`.
Elle remplace l'ancienne base du projet, qui n'existe plus.

- **Cœur IBM** : IBM Telco Customer Churn (7 043 clients fictifs, données d'exemple IBM, Apache 2.0), le jeu d'origine du projet.
- **Extensions synthétiques reproductibles** (graine fixe) : provinces, forfaits, abonnements,
  usage mensuel, factures, paiements, tickets, sites radio, incidents et investissements réseau.
- **Date de photographie** : 31/12/2025. Historique d'activité : janvier 2024 à décembre 2025.

## Schémas et tables

| Schéma | Table | Lignes | Contenu |
| --- | --- | --- | --- |
| ref | regions | 10 | Provinces desservies |
| catalog | plans | 10 | Forfaits mobile (4G/5G) et Internet fixe (DSL/fibre) |
| crm | customers | 7 043 | Clients, statut brut du contrat, date de résiliation |
| crm | contracts | 7 043 | Engagement, mode de paiement, montants |
| crm | customer_services | 7 043 | Téléphonie, Internet et options |
| crm | subscriptions | 15 875 | Lignes mobiles et accès Internet |
| billing | invoices | 115 929 | Factures mensuelles |
| billing | payments | 113 905 | Paiements |
| usage | monthly_usage | 115 929 | Data, voix, SMS, itinérance par mois |
| support | tickets | 6 915 | Réclamations clients |
| network | sites | 755 | Sites radio |
| network | incidents | 4 558 | Incidents réseau |
| network | investments | 285 | Investissements réseau 2020-2025 |

Le détail des colonnes est dans `schema.sql` ; chaque table et colonne porte un commentaire
en français (`COMMENT ON`), utile au service de schéma du projet.

## Règles métier et vues KPI

Les définitions qui changent d'un opérateur à l'autre (client actif, perdu, dormant, churn,
chiffre d'affaires, ARPU, retard de paiement, segments, SLA, incident long) ne sont pas
écrites dans les requêtes. Elles sont réparties ainsi (fichier `business_rules.sql`) :

- **Règles.** La table `rules.business_rules` contient une ligne par règle, avec son type, ses
  bornes, son unité, une description en français et sa valeur par défaut.
- **Vue pivot.** `rules.v_current` présente une colonne typée par règle.
- **Vues KPI.** Les vues du schéma `kpi` appliquent ces règles :

| Vue | Contenu |
| --- | --- |
| `kpi.v_customers` | Clients avec état (`active`, `dormant`, `lost`), `is_active`, `is_lost`, `is_dormant`, `lost_date`, `tenure_band`, `value_segment` |
| `kpi.v_lost_customers` | Clients perdus : `lost_date` et `loss_type` (`contract_termination`, `silent`, `involuntary`) |
| `kpi.v_customer_activity` | Dernier mois d'activité et jours sans activité |
| `kpi.v_churn_base`, `kpi.v_churn_rate_yearly` | Base et taux de churn par année |
| `kpi.v_customer_monthly_revenue`, `kpi.v_monthly_arpu` | Chiffre d'affaires mensuel par client, ARPU |
| `kpi.v_invoices` | Factures avec `payment_state`, `is_late`, `is_unpaid`, `days_late` |
| `kpi.v_tickets` | Tickets avec durée de résolution, SLA et satisfaction |
| `kpi.v_incidents` | Incidents avec durée et `is_long` |

| Règle | Valeur par défaut | Signification | Valeurs possibles |
| --- | --- | --- | --- |
| `billing.late_grace_days` | 0 jours | Tolérance de paiement | 0–60 |
| `churn.include_involuntary` | false | Churn involontaire | true, false |
| `churn.include_silent` | false | Churn silencieux | true, false |
| `churn.involuntary_unpaid_invoices` | 2 factures | Impayés consécutifs avant perte | 1–12 |
| `churn.rate_base` | present_during_period | Base du taux de churn | present_during_period, present_at_start |
| `churn.silent_after_days` | 180 jours | Délai du churn silencieux | 30–730 |
| `customers.dormancy_days` | 90 jours | Délai de dormance | 30–730 |
| `customers.dormant_counts_as_active` | true | Dormants comptés comme actifs | true, false |
| `general.reference_date` | 2025-12-31 | Date de référence | date (AAAA-MM-JJ) |
| `network.long_incident_hours` | 24 heures | Seuil « incident long » | 1–720 |
| `revenue.arpu_exclude_inactive_months` | false | ARPU sur les seuls clients consommateurs | true, false |
| `revenue.basis` | invoiced | Base du chiffre d'affaires | invoiced, collected |
| `revenue.tax_rate_pct` | 0 % | Taux de taxes inclus | 0–50 |
| `segmentation.tenure_loyal_min_months` | 36 mois | Seuil « client fidèle » | 1–240 |
| `segmentation.tenure_new_max_months` | 12 mois | Seuil « nouveau client » | 1–120 |
| `segmentation.value_high_min_usd` | 70 USD/mois | Seuil « forte valeur » | 0–1000 |
| `segmentation.value_low_max_usd` | 35 USD/mois | Seuil « faible valeur » | 0–1000 |
| `support.csat_min_score` | 4 note sur 5 | Note minimale « satisfait » | 1–5 |
| `support.sla_high_hours` | 24 heures | SLA priorité haute | 1–720 |
| `support.sla_low_hours` | 168 heures | SLA priorité basse | 1–2160 |
| `support.sla_medium_hours` | 72 heures | SLA priorité moyenne | 1–720 |

Garde-fous de la table des règles :

- **Validation des valeurs.** Des contraintes et un trigger vérifient le type, les bornes et
  les valeurs permises.
- **Cohérence entre règles.** Par exemple, le seuil « nouveau client » doit rester inférieur
  au seuil « client fidèle ».
- **Suppression interdite.** Une règle ne peut pas être supprimée.
- **Historique.** Chaque changement est enregistré dans `rules.business_rules_history`.

Les valeurs par défaut reproduisent les anciennes définitions. Exemple de changement, avec
le rôle propriétaire ou `telecom_rules_admin` :

```sql
UPDATE rules.business_rules SET value = 'true', updated_by = 'direction_marketing'
WHERE rule_key = 'churn.include_silent';
```

**Attention.** Le dataset est généré avec les valeurs par défaut. Après un changement, ses
résultats de référence ne valent plus pour l'évaluation : remettez les valeurs par défaut,
ou régénérez le dataset.

## Clients dormants

Environ 2 % des clients non résiliés (66) ont un usage nul sur leurs 2 à 8 derniers mois,
tout en restant facturés. Ils sont tirés avec un générateur aléatoire séparé (graine + 1) :
le reste des données est identique à la version précédente.

## Rôles

| Rôle | Droits |
| --- | --- |
| `pgadmin` | Superutilisateur de l'instance |
| `telecom_owner` | Propriétaire de la base, charge les données |
| `telecom_readonly` | SELECT uniquement, transactions en lecture seule par défaut, délai de 15 s |
| `telecom_rules_admin` | Sans connexion. À attribuer à la personne qui fixe les règles : modifie la valeur des règles, rien d'autre |

Les mots de passe sont générés et rangés dans `db.env`. Ce fichier est local : ne pas le
partager ni le versionner. Le backend du projet doit utiliser `telecom_readonly` pour
exécuter le SQL généré.

## Démarrer, arrêter, reconstruire

Première installation (après un clone) : PostgreSQL 16 ou plus récent doit être installé.
Le script génère `db.env`, crée l'instance dans `telecom_db/pgdata` (port 5433, localhost) et la démarre.

```powershell
python telecom_db\init_instance.py --pg-bin "C:\Program Files\PostgreSQL\19\bin"
```

Ensuite :

```powershell
& "C:\Program Files\PostgreSQL\19\bin\pg_ctl.exe" -D telecom_db\pgdata -l telecom_db\pgdata.log start
```
```powershell
& "C:\Program Files\PostgreSQL\19\bin\pg_ctl.exe" -D telecom_db\pgdata stop
```
```powershell
python telecom_db\build_database.py
```

La reconstruction supprime puis recrée la base `telecom` de cette instance (jamais celle de
votre serveur PostgreSQL habituel sur le port 5432).
