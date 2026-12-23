---
pretty_name: Telecom NL2SQL FR
language:
- fr
license: apache-2.0
task_categories:
- table-question-answering
- text-generation
tags:
- text-to-sql
- nl2sql
- sql
- postgresql
- telecom
- churn
- french
size_categories:
- 1K<n<10K
source_datasets:
- gretelai/synthetic_text_to_sql
- trl-lab/SQaLe-text-to-SQL-dataset
- NumbersStation/NSText2SQL
configs:
- config_name: pairs
  default: true
  data_files:
  - split: train
    path: dataset/hf/pairs/train.parquet
  - split: validation
    path: dataset/hf/pairs/validation.parquet
  - split: test
    path: dataset/hf/pairs/test.parquet
- config_name: followups
  data_files:
  - split: train
    path: dataset/hf/followups/train.parquet
  - split: validation
    path: dataset/hf/followups/validation.parquet
  - split: test
    path: dataset/hf/followups/test.parquet
---

# Telecom NL2SQL FR

> **Le dataset est publié à deux endroits :**
> - **Hugging Face** : [huggingface.co/datasets/Kendji336/telecom-nl2sql-fr](https://huggingface.co/datasets/Kendji336/telecom-nl2sql-fr), avec la visionneuse et `load_dataset`
> - **GitHub** : [github.com/kennedy336/telecom-nl2sql-datasets](https://github.com/kennedy336/telecom-nl2sql-datasets), avec la base, les scripts et l'historique

Jeu de données de **questions en français et de requêtes PostgreSQL** sur une base télécom
de démonstration : clients, churn, forfaits, usage, facturation, support et réseau.
Chaque requête a été exécutée sur la base, et seules celles qui renvoient un résultat
non vide sont gardées. Le dépôt contient aussi la base, ses scripts et les règles métier.

*English summary: 3,569 French question / PostgreSQL query pairs and 540 two-turn
follow-up dialogues about a demo telecom database (customers, churn, plans, usage,
billing, support, network). Every query was executed against the database. Business
definitions such as churn or ARPU are never hard-coded: they live in a rules table and
in `kpi.*` views that each operator can configure. Splits are made by template, so no
test template is seen in training. Licence: Apache 2.0, third-party parts keep their
own licences (see NOTICE).*

## En bref

| Élément | Valeur |
| --- | --- |
| Paires question/SQL | 3 569 : train 2 923, validation 250, test 396 |
| Requêtes SQL distinctes | 1 964 |
| Gabarits | 209 : train 118, validation 37, test 54 |
| Dialogues de suivi en deux tours | 540 : train 304, validation 100, test 136 |
| Difficulté | facile 323, moyen 1 162, difficile 1 607, extra 477 |
| Requêtes très complexes | 173 paires (jusqu'à 9 jointures, 6 CTE, 5 fonctions de fenêtre) |
| Paires qui dépendent des règles métier | 2 374 |
| Langue | français |
| Dialecte SQL | PostgreSQL, validé par SQLGlot et par exécution |

Le split `validation` correspond aux fichiers `dev` du dépôt.

## Utilisation

```python
from datasets import load_dataset

paires = load_dataset("Kendji336/telecom-nl2sql-fr", "pairs")
dialogues = load_dataset("Kendji336/telecom-nl2sql-fr", "followups")
```

Pour évaluer un modèle, il faut la base : la section « Reconstruire de zéro » explique
comment la recréer. La métrique conseillée est l'exactitude d'exécution (EX) : comparer
le résultat de la requête prédite à celui de la requête de référence, sans tenir compte
de l'ordre des lignes quand `order_matters` vaut `false`.

## Champs

**Configuration `pairs`** : `id`, `split`, `db_id`, `question`, `sql`, `template_id`,
`seeds` (exemples sources qui ont inspiré le gabarit), `theme`, `difficulty`,
`paraphrase_type`, `tables`, `sql_features` (jointures, sous-requêtes, CTE, fenêtres…),
`order_matters`, `slot_values`, `result_columns`, `result_row_count`, `result_preview`
(5 premières lignes), `result_hash`, `exec_ms`, `uses_business_rules` et `rules_version`
(empreinte des règles en vigueur lors de la génération).

**Configuration `followups`** : `dialog_id`, `split`, `template_id`, `changed_slot` et
`turns` (deux tours, chacun avec `question`, `sql` et `result_preview`).

Dans les fichiers Parquet, `slot_values` et `result_preview` sont du texte JSON, car leurs
types varient d'une ligne à l'autre. Les fichiers JSON Lines de `dataset/output/`
gardent la forme d'origine.

## Règles métier : aucun seuil en dur

Le churn, l'ARPU, les retards, les segments ou les SLA se définissent différemment d'un
opérateur à l'autre. Les requêtes n'écrivent donc aucun de ces seuils : elles lisent les
vues `kpi.*`, qui appliquent les 21 règles de la table `rules.business_rules`. Un opérateur
qui change ses règles obtient ses propres chiffres avec les mêmes requêtes.

Les résultats de référence correspondent aux règles par défaut. Toutes les requêtes ont
été réexécutées sous trois autres jeux de règles, sans aucune erreur. Le détail est dans
`dataset/README.md` et `telecom_db/README.md`.

## Construction

1. **Base.** Les 7 043 clients fictifs du jeu IBM Telco Customer Churn forment le cœur de
   la base. Des tables synthétiques reproductibles le complètent : provinces, forfaits,
   usage, factures, paiements, tickets et réseau.
2. **Exemples sources.** 100 exemples télécom de Gretel, 26 de SQaLe et 4 de NSText2SQL.
3. **Gabarits.** Chaque exemple source a inspiré un ou plusieurs gabarits écrits à la main
   pour les vraies tables, avec deux ou trois formulations en français.
4. **Validation.** Contrôle statique par SQLGlot, puis exécution avec un rôle en lecture
   seule. Les résultats vides ou de plus de 500 lignes sont rejetés.
5. **Découpage.** Par gabarit, et stratifié par thème : aucun gabarit du test n'est vu à
   l'entraînement.
6. **Reproductibilité.** Base reconstruite de zéro, puis chaque requête réexécutée et
   comparée à son résultat de référence : 3 569 sur 3 569 identiques.

## Limites

- Hors du cœur IBM, les données sont synthétiques : les tendances sont plausibles, mais
  ne décrivent aucun opérateur réel.
- Les questions viennent de gabarits : leur diversité linguistique est limitée.
- Les valeurs du catalogue IBM restent en anglais (`'Fiber optic'`, `'Month-to-month'`),
  alors que les questions sont en français.
- Aucun modèle n'a encore été évalué sur ce dataset.

## Contenu du dépôt

| Dossier | Contenu |
| --- | --- |
| `dataset/` | Splits en JSON Lines (`output/`) et en Parquet (`hf/`), dialogues, exemples sources, statistiques. Fiche détaillée : `dataset/README.md` |
| `telecom_db/` | Schéma, règles métier, vues KPI et scripts de création de la base. Voir `telecom_db/README.md` |
| `sources/ibm_telco/` | Fichier IBM Telco Customer Churn d'origine |
| `scripts/` | Sélection des exemples sources, génération, vérification, test de robustesse et export Parquet |

Les gros fichiers de données sont stockés avec Git LFS. Pour les récupérer avec un clone :

```powershell
git lfs install
```
```powershell
git clone https://github.com/kennedy336/telecom-nl2sql-datasets.git
```

## Reconstruire de zéro

Prérequis : Python 3.11 ou plus récent, et PostgreSQL 16 ou plus récent installé localement.

```powershell
python -m pip install -r requirements.txt
```
```powershell
python telecom_db/init_instance.py
```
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

Tout est déterministe, car les graines aléatoires sont fixes. Régénérer les exemples
sources n'est pas nécessaire : il faudrait retélécharger Gretel et les autres datasets
dans `sources/`, puis relancer `scripts/select_gretel_seeds.py` et
`scripts/select_other_seeds.py`.

## Sources, auteurs et licences

Le dataset est publié sous **licence Apache 2.0** (fichier `LICENSE`). Les parties reprises
de tiers gardent leur licence. Le fichier `NOTICE` les détaille et doit accompagner toute
redistribution.

| Source | Auteurs | Licence | Ce qui en est repris |
| --- | --- | --- | --- |
| [IBM Telco Customer Churn](https://github.com/IBM-Labs/telco-customer-churn-on-icp4d), source officielle IBM ([description](https://www.ibm.com/docs/en/cognos-analytics/11.1.0?topic=samples-telco-customer-churn)) | IBM | Apache 2.0 | `sources/ibm_telco/dataset.csv`, identique au fichier IBM, et les tables `crm.*` |
| [gretelai/synthetic_text_to_sql](https://huggingface.co/datasets/gretelai/synthetic_text_to_sql) | Yev Meyer, Marjan Emadi, Dhruv Nathawani, Lipika Ramaswamy, Kendrick Boyd, Maarten Van Segbroeck, Matthew Grossman, Piotr Mlocek, Drew Newberry (Gretel.ai) | Apache 2.0 | 100 exemples sources |
| [trl-lab/SQaLe-text-to-SQL-dataset](https://huggingface.co/datasets/trl-lab/SQaLe-text-to-SQL-dataset) | Cornelius Wolff, Daniel Gomm, Madelon Hulsebos (TRL Lab) ; schémas issus de SchemaPile (Till Döhmen, Radu Geacu, Madelon Hulsebos, Sebastian Schelter) | MIT | 26 exemples sources |
| [NumbersStation/NSText2SQL](https://huggingface.co/datasets/NumbersStation/NSText2SQL), sous-ensemble [b-mc2/sql-create-context](https://huggingface.co/datasets/b-mc2/sql-create-context) | Numbers Station Labs ; b-mc2 ; WikiSQL : Victor Zhong, Caiming Xiong, Richard Socher | CC BY 4.0 | 4 exemples sources |

**Auteur du dataset** : Kennedy ([kennedy336](https://github.com/kennedy336)), avec l'aide de
l'assistant Claude Code (Anthropic). La fiche détaillée suit le cadre *Datasheets for
Datasets* (Gebru et al., 2021).

## Citation

```bibtex
@misc{telecom_nl2sql_fr_2026,
  author = {Kennedy},
  title  = {Telecom NL2SQL FR : questions en français et requêtes PostgreSQL sur une base télécom},
  year   = {2026},
  url    = {https://github.com/kennedy336/telecom-nl2sql-datasets}
}
```

Merci de citer aussi les travaux sources :

```bibtex
@software{gretel-synthetic-text-to-sql-2024,
  author = {Meyer, Yev and Emadi, Marjan and Nathawani, Dhruv and Ramaswamy, Lipika and Boyd, Kendrick and Van Segbroeck, Maarten and Grossman, Matthew and Mlocek, Piotr and Newberry, Drew},
  title  = {{Synthetic-Text-To-SQL}: A synthetic dataset for training language models to generate SQL queries from natural language prompts},
  month  = {April},
  year   = {2024},
  url    = {https://huggingface.co/datasets/gretelai/synthetic-text-to-sql}
}

@inproceedings{wolff2025sqale,
  title     = {{SQ}aLe: A large text-to-{SQL} corpus grounded in real schemas},
  author    = {Cornelius Wolff and Daniel Gomm and Madelon Hulsebos},
  booktitle = {EurIPS 2025 Workshop: AI for Tabular Data},
  year      = {2025},
  url       = {https://openreview.net/forum?id=6PsKDjgoEy}
}

@article{dohmen2024schemapile,
  title     = {Schemapile: A large collection of relational database schemas},
  author    = {D{\"o}hmen, Till and Geacu, Radu and Hulsebos, Madelon and Schelter, Sebastian},
  journal   = {Proceedings of the ACM on Management of Data},
  volume    = {2},
  number    = {3},
  pages     = {1--25},
  year      = {2024},
  publisher = {ACM New York, NY, USA}
}

@software{numbersstation2023NSText2SQL,
  author = {Numbers Station Labs},
  title  = {NSText2SQL: An Open Source Text-to-SQL Dataset for Foundation Model Training},
  month  = {July},
  year   = {2023},
  url    = {https://github.com/NumbersStationAI/NSQL}
}

@misc{b-mc2_2023_sql-create-context,
  title  = {sql-create-context Dataset},
  author = {b-mc2},
  year   = {2023},
  url    = {https://huggingface.co/datasets/b-mc2/sql-create-context}
}

@article{zhong2017seq2sql,
  title   = {Seq2SQL: Generating Structured Queries from Natural Language using Reinforcement Learning},
  author  = {Zhong, Victor and Xiong, Caiming and Socher, Richard},
  journal = {CoRR},
  volume  = {abs/1709.00103},
  year    = {2017}
}
```

Données IBM : IBM, *Telco Customer Churn*, données d'exemple, dépôt
https://github.com/IBM-Labs/telco-customer-churn-on-icp4d (Apache 2.0).
