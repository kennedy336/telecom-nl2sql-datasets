"""Sélectionne des graines télécom complémentaires hors Gretel.

Sources (extraits récupérés via l'API de recherche Hugging Face, dossier
sources/hf_telecom_probe) :
- trl-lab/SQaLe-text-to-SQL-dataset : schémas réels (SchemaPile) ; on garde les
  lignes dont la QUESTION ou la REQUÊTE porte sur un concept télécom.
- NumbersStation/NSText2SQL (WikiSQL / sql-create-context) : questions sur les
  fournisseurs télécom (dédoublonnées).
Sortie : dataset/seeds/other_telecom_seeds.jsonl
"""
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "sources" / "hf_telecom_probe"
OUT = ROOT / "dataset" / "seeds" / "other_telecom_seeds.jsonl"

TEL = re.compile(
    r"\b(telecom\w*|subscriber\w*|msisdn|cdr|call\s?(?:record|log|duration)\w*|sim\b|tariff\w*|roaming|bandwidth|"
    r"cell\s?(?:tower|site)\w*|base\s?station\w*|network\s?device\w*|network\s?outage\w*|data\s?plan\w*|mobile\s?plan\w*|"
    r"broadband|5g|4g|lte|latency|signal\s?strength|alert\s?rule\w*|sms)\b", re.I)


def load(name):
    path = PROBE / name
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    rng = random.Random(7)
    seeds = []
    seen = set()
    for name in ("trl-lab__SQaLe-text-to-SQL-dataset__telecom.jsonl", "trl-lab__SQaLe-text-to-SQL-dataset__churn.jsonl"):
        for r in load(name):
            text = r["question"] + " " + r["query"]
            hits = {m.lower() for m in TEL.findall(text)}
            if len(hits) >= 1 and r["question"] not in seen and r["query"].lstrip().upper().startswith(("SELECT", "WITH")):
                seen.add(r["question"])
                seeds.append({"source": "trl-lab/SQaLe-text-to-SQL-dataset", "license": "voir carte du dataset",
                              "question_en": r["question"], "sql": r["query"], "num_joins": r.get("num_joins"),
                              "telecom_terms": sorted(hits)})
    rng.shuffle(seeds)
    # Stratification grossière par nombre de jointures pour garder de la variété
    picked, by_j = [], {}
    for s in seeds:
        by_j.setdefault(min(int(s["num_joins"] or 0), 3), []).append(s)
    for j in sorted(by_j):
        picked += by_j[j][:8]
    ns_seen = set()
    for r in load("NumbersStation__NSText2SQL__telecom.jsonl"):
        q = r["instruction"].rsplit("--", 1)[-1].strip()
        if q.lower() in ns_seen:
            continue
        ns_seen.add(q.lower())
        picked.append({"source": f"NumbersStation/NSText2SQL ({r['source']})", "license": "voir carte du dataset",
                       "question_en": q, "sql": r["output"], "num_joins": 0, "telecom_terms": ["telecom"]})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for i, s in enumerate(picked, 1):
            f.write(json.dumps({"seed_id": f"O{i:03d}", **s}, ensure_ascii=False) + "\n")
    print(f"SQaLe candidats télécom : {len(seeds)} ; graines retenues : {len(picked)} -> {OUT}")


if __name__ == "__main__":
    main()
