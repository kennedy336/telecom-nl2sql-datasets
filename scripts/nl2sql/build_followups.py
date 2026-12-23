"""Dialogues de suivi en deux tours (mémoire conversationnelle du chatbot).

Tour 1 : question complète. Tour 2 : question elliptique (« Et en 2024 ? ») qui ne
change qu'un paramètre ; sa requête de référence est celle du gabarit avec la
nouvelle valeur. Les deux requêtes sont exécutées sur la base ; le dialogue est
gardé seulement si les deux résultats sont non vides et différents.
Le split d'un dialogue est celui de son gabarit dans le dataset principal.

Usage : python scripts/nl2sql/build_followups.py  (après build_dataset.py)
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))
from build_dataset import execute, result_hash, static_check, top_level_order, to_json  # noqa: E402
from dbconn import connect  # noqa: E402
from slots import DOMAINS  # noqa: E402
from templates import T  # noqa: E402

OUT = ROOT / "dataset" / "output"
PER_TEMPLATE = 4

FOLLOWUP = {  # domaine -> formulations du tour 2
    "YEAR_ACTIVITY": ["Et en {v} ?", "Et pour l'année {v} ?", "Même question pour {v}."],
    "YEAR_INVEST": ["Et en {v} ?", "Et pour {v} ?"],
    "YEAR_SIGNUP": ["Et pour {v} ?"],
    "MONTH": ["Et en {v} ?", "Et pour le mois de {v} ?"],
    "QUARTER": ["Et pour {v} ?", "Même chose pour {v}."],
    "REGION": ["Et {v.dans} ?", "Même question {v.dans}.", "Et pour la province {v.de} ?"],
    "CONTRACT": ["Et pour les contrats {v} ?"],
    "INTERNET": ["Et pour les clients {v} ?"],
    "TOP_N": ["Et si on prend les {v} premiers ?"],
}


def main():
    split_of = {}
    for line in (OUT / "all.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        split_of[r["template_id"]] = r["split"]
    rng = random.Random(20251224)
    dialogs, n_try = [], 0
    with connect("readonly") as conn:
        conn.execute("SET statement_timeout = '15s'")
        conn.commit()
        for tpl in T:
            if tpl["tid"] not in split_of:
                continue
            changeable = [n for n, d in tpl["slots"].items() if d in FOLLOWUP]
            if not changeable:
                continue
            made = 0
            for _ in range(PER_TEMPLATE * 4):
                if made >= PER_TEMPLATE:
                    break
                n_try += 1
                values = {n: rng.choice(DOMAINS[d]) for n, d in tpl["slots"].items()}
                slot = rng.choice(changeable)
                dom = tpl["slots"][slot]
                new_v = rng.choice([v for v in DOMAINS[dom] if v != values[slot]])
                values2 = {**values, slot: new_v}
                q1 = rng.choice(tpl["questions"]).format(**values)
                q2 = rng.choice(FOLLOWUP[dom]).format(v=new_v)
                sql1, sql2 = tpl["sql"].format(**values), tpl["sql"].format(**values2)
                results = []
                for sql in (sql1, sql2):
                    tree, err = static_check(sql)
                    if err:
                        results = None; break
                    try:
                        cols, rows, _ = execute(conn, sql)
                    except Exception:
                        conn.rollback(); results = None; break
                    if not rows or all(v is None for r in rows for v in r):
                        results = None; break
                    results.append((rows, top_level_order(tree)))
                if not results:
                    continue
                h1, h2 = (result_hash(r, o) for r, o in results)
                if h1 == h2:
                    continue
                made += 1
                dialogs.append({
                    "dialog_id": f"dlg_{tpl['tid'][1:]}_{made}", "split": split_of[tpl["tid"]],
                    "template_id": tpl["tid"], "changed_slot": slot,
                    "turns": [
                        {"question": q1, "sql": sql1, "result_preview": [[to_json(v) for v in r] for r in results[0][0][:3]]},
                        {"question": q2, "sql": sql2, "result_preview": [[to_json(v) for v in r] for r in results[1][0][:3]]},
                    ],
                })
    with (OUT / "followups.jsonl").open("w", encoding="utf-8") as fh:
        for d in dialogs:
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")
    from collections import Counter
    print(f"Dialogues retenus : {len(dialogs)} (essais : {n_try})", dict(Counter(d["split"] for d in dialogs)))


if __name__ == "__main__":
    main()
