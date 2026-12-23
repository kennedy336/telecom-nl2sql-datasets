# Datasets NL2SQL télécom (français)

Ce dépôt contient la base PostgreSQL télécom de démonstration, ses scripts et le dataset question/SQL en français qui sert à entraîner et évaluer le chatbot NL2SQL. Le code du chatbot est dans un dépôt séparé (`nl2sql-telecom-app`).

## Contenu

| Dossier | Contenu |
| --- | --- |
| `telecom_db/` | Schéma (`schema.sql`), règles métier et vues KPI (`business_rules.sql`), création de l'instance (`init_instance.py`) et chargement (`build_database.py`). Voir `telecom_db/README.md` |
| `sources/ibm_telco/` | Données IBM Telco Customer Churn (CC BY 4.0), cœur réel de la base |
| `scripts/` | Sélection des graines (Gretel et autres datasets), génération, vérification et test de robustesse du dataset |
| `dataset/` | Le dataset : splits, dialogues de suivi, exports pour le projet, statistiques. Voir `dataset/README.md` (fiche du dataset) |

## En bref

- **Paires.** 3 569 paires question/SQL, toutes exécutées sur la base : train 2 923, dev 250, test 396.
- **Dialogues.** 540 dialogues de suivi.
- **Gabarits.** 209 gabarits, dont 27 très complexes : jusqu'à 9 jointures, 6 CTE et 5 fonctions de fenêtre dans une requête.
- **Règles métier.** Le churn, l'ARPU, les retards, les segments et les SLA ne sont jamais écrits en dur. Ils viennent de la table `rules.business_rules` et des vues `kpi.*`, que chaque opérateur règle à sa façon.
- **Robustesse aux règles.** Toutes les requêtes ont été réexécutées sous trois autres jeux de règles : 0 erreur.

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

Tout est déterministe, car les graines aléatoires sont fixes. `verify_dataset.py` vérifie que chaque requête redonne exactement son résultat de référence.

Pour régénérer les graines, il faut retélécharger les sources non versionnées (Gretel, sondage Hugging Face) dans `sources/`, puis relancer `scripts/select_gretel_seeds.py` et `scripts/select_other_seeds.py`. Ce n'est pas nécessaire pour reconstruire la base ni le dataset.

## Provenance

Voir `NOTICE.md` (IBM CC BY 4.0, Gretel Apache 2.0).
