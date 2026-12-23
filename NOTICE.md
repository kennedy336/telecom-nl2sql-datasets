# Provenance et licences des données

Ce dépôt contient des données dérivées de sources tierces. Toute redistribution doit conserver ces attributions.

| Source | Licence | Ce qui en est tiré |
| --- | --- | --- |
| IBM Telco Customer Churn (IBM Sample Data Sets ; miroir Hugging Face `scikit-learn/churn-prediction`) | CC BY 4.0 | `sources/ibm_telco/dataset.csv` et les 7 043 clients de la base `telecom` (tables `crm.*`) |
| gretelai/synthetic_text_to_sql (Gretel.ai) | Apache 2.0 | `dataset/seeds/gretel_telecom_seeds.jsonl` (100 exemples) et les structures de questions/requêtes qui en sont adaptées |
| trl-lab/SQaLe-text-to-SQL-dataset, NumbersStation/NSText2SQL | Voir leurs cartes Hugging Face | `dataset/seeds/other_telecom_seeds.jsonl` (30 graines, 15 exploitées) |

Les tables synthétiques (provinces, forfaits, usage, factures, paiements, tickets, réseau, règles métier) et toutes les paires question/SQL en français ont été générées pour ce projet.

Modifications apportées aux données IBM : renommage et typage des colonnes, répartition dans un schéma relationnel, dates d'inscription et de résiliation reconstituées à partir de l'ancienneté, ajout de données synthétiques reliées aux clients.

Aucune licence n'a encore été choisie pour le code et les données propres au projet : le dépôt est privé, et tous droits sont réservés tant qu'une licence n'est pas ajoutée.
