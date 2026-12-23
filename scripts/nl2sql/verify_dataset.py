"""Vérifie que chaque requête du dataset s'exécute et redonne le résultat enregistré.

Usage : python scripts/nl2sql/verify_dataset.py
Code de sortie 0 si tout concorde, 1 sinon.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))
from build_dataset import execute, result_hash  # noqa: E402
from dbconn import connect  # noqa: E402

OUT = ROOT / "dataset" / "output"


def main():
    rows = [json.loads(l) for l in (OUT / "all.jsonl").read_text(encoding="utf-8").splitlines()]
    ko = []
    with connect("readonly") as conn:
        conn.execute("SET statement_timeout = '15s'")
        conn.commit()
        for r in rows:
            try:
                _, res, _ = execute(conn, r["sql"])
            except Exception as e:
                conn.rollback(); ko.append((r["id"], f"erreur: {e}")); continue
            if result_hash(res, r["order_matters"]) != r["result_hash"]:
                ko.append((r["id"], "résultat différent"))
    print(f"{len(rows) - len(ko)}/{len(rows)} requêtes concordantes")
    for k in ko[:20]:
        print("  ", k)
    sys.exit(1 if ko else 0)


if __name__ == "__main__":
    main()
