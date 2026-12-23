"""Sélectionne 100 exemples télécom de gretelai/synthetic_text_to_sql (Apache 2.0).

Tirage stratifié par complexité SQL, requêtes de lecture uniquement (le projet
n'exécute que des SELECT / WITH). Sortie : dataset/seeds/gretel_telecom_seeds.jsonl
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "sources" / "gretel"
OUT = ROOT / "dataset" / "seeds" / "gretel_telecom_seeds.jsonl"

# Quotas : proportionnels, avec un minimum pour les catégories rares
QUOTAS = {
    "basic SQL": 29, "aggregation": 26, "single join": 15, "subqueries": 10,
    "window functions": 9, "multiple_joins": 6, "set operations": 5, "CTEs": 1,
}


def main():
    df = pd.concat([
        pd.read_parquet(SRC / "train.parquet").assign(gretel_split="train"),
        pd.read_parquet(SRC / "test.parquet").assign(gretel_split="test"),
    ])
    tel = df[(df.domain == "telecommunications")
             & df.sql_task_type.isin(["analytics and reporting", "data retrieval"])
             & df.sql.str.strip().str.upper().str.match(r"^(SELECT|WITH)\b")]
    tel = tel.drop_duplicates(subset="sql_prompt")
    print("candidats lecture seule :", len(tel), file=sys.stderr)
    print(tel.sql_complexity.value_counts().to_string(), file=sys.stderr)

    parts = []
    for cplx, n in QUOTAS.items():
        pool = tel[tel.sql_complexity == cplx]
        parts.append(pool.sample(min(n, len(pool)), random_state=42))
    seeds = pd.concat(parts)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for i, r in enumerate(seeds.itertuples(), start=1):
            f.write(json.dumps({
                "seed_id": f"G{i:03d}",
                "gretel_id": int(r.id),
                "gretel_split": r.gretel_split,
                "sql_complexity": r.sql_complexity,
                "sql_task_type": r.sql_task_type,
                "question_en": r.sql_prompt,
                "sql_context": r.sql_context,
                "sql": r.sql,
            }, ensure_ascii=False) + "\n")
    print(f"{len(seeds)} graines -> {OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
