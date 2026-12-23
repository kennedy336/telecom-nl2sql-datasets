# Telecom NL2SQL FR — fiche du dataset

Dataset de paires **question en français → requête PostgreSQL** sur une base télécom
(clients, churn, forfaits, usage, facturation, support, réseau), construit pour entraîner
et évaluer le chatbot NL-to-SQL du projet. Chaque requête a été **exécutée sur la base** ;
seules celles qui s'exécutent et renvoient un résultat non vide sont gardées.

Fiche rédigée selon le cadre *Datasheets for Datasets* (Gebru et al., 2021).

## En bref

| Élément | Valeur |
| --- | --- |
| Paires question/SQL | 3 569 (train 2 923 · dev 250 · test 396) |
| Requêtes SQL distinctes | 1 964 |
| Gabarits | 209 (train 118 · dev 37 · test 54) |
| Dialogues de suivi (2 tours) | 540 (train 304 · dev 100 · test 136) |
| Difficulté | facile 323 · moyen 1 162 · difficile 1 607 · extra 477 |
| Requêtes très complexes (gabarits T183-T209) | 173 paires (train 113 · dev 17 · test 43) |
| Paires qui dépendent des règles métier | 2 374 (vues `kpi.*` ou table `rules.business_rules`) |
| Langue des questions | français |
| Dialecte SQL | PostgreSQL (validé par SQLGlot et par exécution) |
| Base | `telecom` (voir `../telecom_db/README.md`) |
| Graines | 100 exemples télécom de gretelai/synthetic_text_to_sql (98 adaptés) + 30 graines d'autres datasets (15 exploitées) |

Les chiffres exacts de chaque génération sont dans `output/stats.json`.

## Fichiers

| Fichier | Contenu |
| --- | --- |
| `output/train.jsonl`, `dev.jsonl`, `test.jsonl` | Paires annotées, une par ligne |
| `output/all.jsonl` | Les trois splits réunis |
| `output/followups.jsonl` | Dialogues de suivi en deux tours (mémoire conversationnelle) |
| `output/rejected.jsonl` | Candidats rejetés et motif du rejet |
| `output/stats.json` | Statistiques de la dernière génération |
| `output/project_exports/evaluation_dataset_test.json` | Test au format `evaluation/dataset.json` du projet (`question`, `reference_sql`) |
| `output/project_exports/evaluation_dataset_dev.json` | Dev au même format |
| `output/project_exports/rag_telecom_examples_train.csv` | Train au format RAG du projet (`question,answer`) |
| `output/project_exports/rag_glossaire.csv` | Définitions métier pour le RAG, écrites à la main : elles renvoient vers les vues `kpi.*` et les règles |
| `output/project_exports/sft_train.jsonl` | Train au format conversationnel pour l'affinage (`messages`) |
| `seeds/gretel_telecom_seeds.jsonl` | Les 100 graines Gretel |
| `seeds/other_telecom_seeds.jsonl` | Les 30 graines d'autres datasets |
| `hf/pairs/*.parquet`, `hf/followups/*.parquet` | Copie Parquet des splits pour Hugging Face (`validation` = dev ; `slot_values` et `result_preview` en texte JSON), produite par `scripts/nl2sql/export_hf.py` |

### Champs d'une paire

`id`, `split`, `db_id`, `question`, `sql`, `template_id`, `seeds` (graines d'inspiration),
`theme`, `difficulty`, `paraphrase_type` (`manuelle` ou `indirecte`), `tables`,
`sql_features` (jointures, sous-requêtes, CTE, fenêtres, opérations ensemblistes…),
`order_matters` (le résultat doit-il être comparé dans l'ordre), `slot_values`,
`result_columns`, `result_row_count`, `result_preview` (5 premières lignes),
`result_hash`, `exec_ms`, `uses_business_rules` (la requête lit une vue `kpi.*` ou la table
des règles) et `rules_version` (empreinte des règles en vigueur lors de la génération).

## Motivation

Aucun dataset public text-to-SQL n'est consacré au télécom, ni en français. Le projet
a besoin de paires alignées sur son schéma réel pour : alimenter le RAG (exemples
few-shot), évaluer EX / VES, et éventuellement affiner un modèle.

## Construction

1. **Base** : reconstruite à partir d'IBM Telco Customer Churn (le jeu d'origine du projet,
   7 043 clients fictifs, données d'exemple IBM), étendue par des tables synthétiques cohérentes et reproductibles.
2. **Graines** : 100 exemples télécom de Gretel tirés par strates de complexité SQL
   (requêtes de lecture uniquement), plus 30 exemples télécom trouvés dans SQaLe et
   NSText2SQL via l'API de recherche Hugging Face.
3. **Gabarits** : pour chaque graine, un ou plusieurs gabarits écrits à la main, adaptés
   aux vraies tables et colonnes, avec 2 à 3 formulations françaises. Les valeurs
   françaises sont reliées aux valeurs stockées (« sans engagement » → `'Month-to-month'`).
4. **Instanciation** : chaque gabarit est rempli avec les valeurs réelles de la base
   (provinces, années, mois, forfaits…), au plus 60 combinaisons et 3 formulations par requête.
   Une variante au discours indirect (« Peux-tu me dire combien… ? ») n'est produite que pour
   les questions dont la grammaire s'y prête.
5. **Validation** :
   - statique (SQLGlot, mêmes règles que le `SQLValidator` du projet : une seule instruction
     SELECT / WITH, aucun mot-clé d'écriture) ;
   - exécution réelle avec le rôle `telecom_readonly`, transaction READ ONLY, délai de 15 s ;
   - rejet des résultats vides, entièrement NULL ou de plus de 500 lignes ;
   - détection des gabarits dont le résultat ne varie jamais (paramètre ignoré) ;
   - vérification finale de reproductibilité : base reconstruite de zéro, toutes les
     requêtes réexécutées et comparées à leur empreinte (`verify_dataset.py`).
6. **Dédoublonnage** : questions identiques supprimées ; au plus 3 formulations par requête
   en train, une seule en dev et test.
7. **Découpage** : par gabarit (aucun gabarit du test n'est vu à l'entraînement), stratifié
   par thème : dans chaque thème, environ 15 % des requêtes distinctes en test et 10 % en dev.
   Les gabarits très complexes forment une strate à part, pour que dev et test en contiennent.
   Le thème « regles » (questions sur la table des règles) reste en train.

## Règles métier : aucun seuil en dur

Le churn, l'ARPU, les retards ou les segments se définissent différemment d'un opérateur à
l'autre. Les requêtes du dataset n'écrivent donc aucun de ces seuils : elles lisent des vues
qui appliquent les règles de l'opérateur, rangées dans `rules.business_rules`
(21 règles, voir `../telecom_db/README.md`). Chaque opérateur change ses règles ; les mêmes
requêtes donnent alors ses propres chiffres.

| Notion | Vue à utiliser | Règles qui la définissent |
| --- | --- | --- |
| Client actif, dormant, perdu | `kpi.v_customers` (`is_active`, `is_dormant`, `is_lost`, `customer_state`) | `customers.*`, `churn.*`, `general.reference_date` |
| Clients perdus et type de perte | `kpi.v_lost_customers` (`lost_date`, `loss_type`) | `churn.include_silent`, `churn.include_involuntary`… |
| Taux de churn annuel | `kpi.v_churn_rate_yearly`, `kpi.v_churn_base` | `churn.rate_base` |
| Chiffre d'affaires, ARPU | `kpi.v_customer_monthly_revenue`, `kpi.v_monthly_arpu` | `revenue.basis`, `revenue.tax_rate_pct`, `revenue.arpu_exclude_inactive_months` |
| Factures en retard, impayées | `kpi.v_invoices` (`payment_state`, `is_late`, `days_late`) | `billing.late_grace_days` |
| Ancienneté, valeur | `kpi.v_customers` (`tenure_band`, `value_segment`) | `segmentation.*` |
| SLA, satisfaction | `kpi.v_tickets` (`within_sla`, `is_satisfied`) | `support.*` |
| Incident long | `kpi.v_incidents` (`is_long`) | `network.long_incident_hours` |

- Un seuil donné dans la question (« plus de 100 dollars ») reste écrit dans la requête :
  c'est l'utilisateur qui le fixe, pas une définition métier.
- Les faits bruts restent lus dans les tables (montant facturé, paiements, statut d'un
  abonnement ou d'un site).
- Les valeurs par défaut reproduisent exactement les anciennes définitions : les chiffres
  (churn 2024 = 14,69 %, ARPU 2024 = 69,03 USD…) n'ont pas changé.
- `build_dataset.py` refuse de générer si une règle n'est pas à sa valeur par défaut :
  les résultats de référence (`result_hash`) correspondent toujours aux règles par défaut,
  identifiées par `rules_version`.

### Robustesse aux règles

`scripts/nl2sql/test_rule_robustness.py` réexécute les 1 964 requêtes distinctes sous trois
autres jeux de règles (modifiés dans une transaction annulée à la fin) :

| Scénario | Erreurs | Résultats modifiés (sur 1 278 requêtes qui lisent les règles) |
| --- | --- | --- |
| Opérateur strict (churn silencieux et involontaire, dormants exclus, CA encaissé hors taxe 16 %, tolérance 5 jours) | 0 | 560 |
| Autres segments et SLA (6/24 mois, 50/90 USD, SLA 12/48/120 h, CSAT 5, incident long 12 h) | 0 | 65 |
| Date de référence au 30/06/2025 | 0 | 711 |

Aucune requête ne casse, et aucune requête sans règle ne change de résultat : les requêtes
suivent bien les règles. Détail dans `output/rule_robustness.json`.

## Limites connues

- **Données synthétiques hors cœur IBM** : régions, usage, factures, tickets et réseau sont
  générés ; les tendances sont plausibles mais ne décrivent aucun opérateur réel.
- **Diversité linguistique bornée** : questions issues de gabarits ; un modèle peut
  sur-apprendre leurs tournures. Les splits par gabarit mesurent la généralisation à de
  nouvelles structures, pas à un langage spontané.
- **Valeurs du catalogue** : les valeurs IBM sont en anglais (`'Fiber optic'`, `'Electronic check'`) ;
  les questions sont en français.
- **2 graines Gretel non adaptables** : conformité réglementaire (G013) et ordre d'arrivée
  entre abonnés mobile et fixe (G059), faute de données correspondantes.
- **Comparaison EX** : pour `order_matters = false`, comparer les résultats sans tenir compte
  de l'ordre des lignes.
- **Aucune ligne de base modèle** : Ollama n'étant pas installé sur la machine de construction,
  le dataset n'a pas encore été testé avec Qwen3-Coder. La référence « exemple d'entraînement
  le plus proche » obtient 0 % d'EX en dev et en test, ce qui confirme qu'aucun gabarit
  d'évaluation n'est vu à l'entraînement.
- **Résultats de référence liés aux règles par défaut** : une évaluation sur une base dont
  les règles ont été modifiées doit recalculer les résultats de référence.
- **Clients dormants** : environ 2 % des clients (66) n'ont plus de consommation sur leurs
  derniers mois ; ce comportement est synthétique.

## Licences et provenance

Le dataset est publié sous licence Apache 2.0 (`../LICENSE`). Les parties reprises de tiers
gardent leur licence ; les sources, leurs auteurs et leurs licences sont détaillés dans
`../NOTICE` et dans la fiche à la racine du dépôt (`../README.md`).

| Source | Licence | Usage |
| --- | --- | --- |
| IBM Telco Customer Churn (dépôt officiel IBM `telco-customer-churn-on-icp4d`) | Apache 2.0 | Données clients de la base |
| gretelai/synthetic_text_to_sql | Apache 2.0 | Graines (structures de questions et requêtes) |
| trl-lab/SQaLe-text-to-SQL-dataset | MIT | Graines complémentaires |
| NumbersStation/NSText2SQL, sous-ensemble b-mc2/sql-create-context (issu de WikiSQL) | CC BY 4.0 | Graines complémentaires |

## Régénérer

```powershell
python telecom_db/build_database.py
```
```powershell
python scripts/nl2sql/build_dataset.py
```
```powershell
python scripts/nl2sql/build_followups.py
```
```powershell
python scripts/nl2sql/verify_dataset.py
```
```powershell
python scripts/nl2sql/test_rule_robustness.py
```
```powershell
python scripts/nl2sql/export_hf.py
```

La génération est déterministe (graines aléatoires fixes) : les mêmes commandes
redonnent le même dataset.
