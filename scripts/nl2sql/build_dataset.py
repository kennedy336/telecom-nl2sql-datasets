"""Construit le dataset NL-to-SQL télécom (français -> PostgreSQL).

Étapes :
1. Instanciation des gabarits (templates.py) avec les valeurs réelles (slots.py).
2. Contrôle statique SQLGlot : une seule instruction SELECT / WITH, aucun mot-clé interdit
   (mêmes règles que le SQLValidator du projet).
3. Exécution réelle sur la base (rôle telecom_readonly, transaction READ ONLY, délai 15 s).
4. Filtrage qualité : erreur, résultat vide ou entièrement NULL, résultat trop long.
5. Dédoublonnage (questions identiques ; au plus 3 questions par requête identique).
6. Annotation : difficulté, fonctionnalités SQL, tables, ordre significatif, aperçu du résultat.
7. Découpage train / dev / test PAR GABARIT (aucun gabarit du test n'est vu à l'entraînement).
8. Exports : JSONL, format d'évaluation du projet, CSV pour le RAG, statistiques.

Usage : python scripts/nl2sql/build_dataset.py
"""
from __future__ import annotations

import csv
import decimal
import datetime as dt
import hashlib
import itertools
import json
import random
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import sqlglot
from sqlglot import exp

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))
from dbconn import connect  # noqa: E402
from slots import DOMAINS  # noqa: E402
from templates import T  # noqa: E402

OUT = ROOT / "dataset" / "output"
SEED = 20251223
MAX_PER_TEMPLATE = 60      # plafond d'instances par gabarit (équilibre du dataset)
MAX_Q_PER_SQL = 3          # paraphrases maximum pour une même requête
MAX_ROWS = 500             # au-delà, la réponse n'est pas exploitable dans un chat
SPLIT_RATIO = {"test": 0.15, "dev": 0.10}
FORBIDDEN = {"DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "CREATE", "TRUNCATE", "GRANT", "REVOKE", "MERGE", "COPY"}


# ---------------------------------------------------------------------------
# 1. Instanciation
# ---------------------------------------------------------------------------

INVERSION = re.compile(r"-(?:t-)?(?:il|elle|ils|elles|on|nous|vous)\b|-t-")
WRAPPERS = ["Peux-tu me dire {q} ?", "Pouvez-vous m'indiquer {q} ?", "J'aimerais savoir {q}."]


def indirect_variants(q: str) -> list[str]:
    """Variantes au discours indirect, seulement quand la grammaire s'y prête
    (question directe en Combien/Quel… sans inversion du sujet)."""
    if not re.match(r"^(Combien|Quel|Quelle|Quels|Quelles)\b", q) or not q.endswith("?") or INVERSION.search(q):
        return []
    core = q[0].lower() + q[1:-1].rstrip()
    return [w.format(q=core) for w in WRAPPERS]


TARGET_PER_TEMPLATE = 75
MAX_K = 3  # formulations par combinaison de valeurs (= MAX_Q_PER_SQL)


def instantiate():
    rng = random.Random(SEED)
    out = []
    for tpl in T:
        names = list(tpl["slots"])
        domains = [DOMAINS[tpl["slots"][n]] for n in names]
        combos = list(itertools.product(*domains)) if names else [()]
        rng_t = random.Random(f"{SEED}-{tpl['tid']}")
        rng_t.shuffle(combos)
        combos = combos[:MAX_PER_TEMPLATE]
        manual = tpl["questions"]
        k = min(MAX_K, max(1, -(-TARGET_PER_TEMPLATE // len(combos))))
        for i, combo in enumerate(combos):
            values = dict(zip(names, combo))
            # 1re formulation : rotation sur les formulations rédigées à la main
            first = manual[i % len(manual)]
            pool = [(first, "manuelle")]
            others = [q for q in manual if q != first]
            rng_t.shuffle(others)
            pool += [(q, "manuelle") for q in others]
            variants = indirect_variants(first)
            rng_t.shuffle(variants)
            pool += [(q, "indirecte") for q in variants]
            # alterner : manuelle d'abord, puis mélange manuelle/indirecte
            chosen = [pool[0]] + sorted(pool[1:], key=lambda _: rng_t.random())[:k - 1]
            for qtext, kind in chosen:
                out.append({
                    "template_id": tpl["tid"], "seeds": tpl["seeds"], "theme": tpl["theme"],
                    "question": qtext.format(**values),
                    "paraphrase_type": kind,
                    "sql": tpl["sql"].format(**values),
                    "slot_values": {kk: v.sql for kk, v in values.items()},
                })
    rng.shuffle(out)
    return out


# ---------------------------------------------------------------------------
# 2. Contrôle statique et annotation
# ---------------------------------------------------------------------------

def static_check(sql: str):
    try:
        stmts = sqlglot.parse(sql, read="postgres")
    except sqlglot.errors.ParseError as e:
        return None, f"parse_error: {str(e)[:120]}"
    stmts = [s for s in stmts if s is not None]
    if len(stmts) != 1:
        return None, "plusieurs_instructions"
    tree = stmts[0]
    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except)) and not tree.find(exp.Select):
        return None, "pas_un_select"
    tokens = {tok.text.upper() for tok in sqlglot.tokenize(sql, read="postgres")}
    bad = FORBIDDEN & tokens
    if bad:
        return None, f"mot_cle_interdit: {sorted(bad)}"
    return tree, None


def features(tree) -> dict:
    f = {
        "joins": len(list(tree.find_all(exp.Join))),
        "aggregates": len(list(tree.find_all(exp.AggFunc))),
        "group_by": tree.find(exp.Group) is not None,
        "having": tree.find(exp.Having) is not None,
        "order_by": tree.find(exp.Order) is not None,
        "limit": tree.find(exp.Limit) is not None,
        "subqueries": len(list(tree.find_all(exp.Subquery))) + len([s for s in tree.find_all(exp.Exists)]),
        "cte": tree.find(exp.With) is not None,
        "set_op": tree.find(exp.Union, exp.Intersect, exp.Except) is not None,
        "window": tree.find(exp.Window) is not None,
        "case": tree.find(exp.Case) is not None,
        "filter_agg": tree.find(exp.Filter) is not None,
    }
    where = tree.find(exp.Where)
    f["where_conditions"] = (len(list(where.find_all(exp.And))) + 1) if where else 0
    tables = sorted({f"{t.db}.{t.name}" if t.db else t.name for t in tree.find_all(exp.Table)})
    f["tables"] = [x for x in tables if "." in x]
    return f


def difficulty(f: dict) -> str:
    nested = f["subqueries"] + int(f["cte"]) + int(f["set_op"])
    advanced = int(f["window"]) + int(f["having"]) + int(f["case"])
    if nested >= 2 or (nested and (f["window"] or f["joins"] >= 3)) or (f["window"] and f["joins"] >= 2):
        return "extra"
    if nested or f["window"] or (f["joins"] >= 2 and (f["group_by"] or f["where_conditions"] >= 3)) or advanced >= 2:
        return "hard"
    if f["joins"] or f["group_by"] or f["order_by"] or f["limit"] or f["where_conditions"] >= 2 or f["filter_agg"]:
        return "medium"
    return "easy"


def top_level_order(tree) -> bool:
    node = tree.args.get("this") if isinstance(tree, exp.With) else tree
    return bool(tree.args.get("order") or (node is not None and node.args.get("order")))


# ---------------------------------------------------------------------------
# 3. Exécution
# ---------------------------------------------------------------------------

def to_json(v):
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return v


def execute(conn, sql: str):
    t0 = time.perf_counter()
    with conn.transaction():
        conn.execute("SET TRANSACTION READ ONLY")
        cur = conn.execute(sql)
        rows = cur.fetchmany(MAX_ROWS + 1)
        cols = [d.name for d in cur.description]
    ms = (time.perf_counter() - t0) * 1000
    return cols, rows, ms


def result_hash(rows, ordered: bool) -> str:
    norm = [json.dumps([to_json(v) for v in r], default=str) for r in rows]
    if not ordered:
        norm.sort()
    return hashlib.sha1("\n".join(norm).encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def split_templates(kept):
    """Découpage par gabarit, stratifié par thème.

    Dans chaque thème : ~15 % des requêtes distinctes en test, ~10 % en dev, au moins
    55 % en train ; un gabarit n'est jamais coupé entre deux splits.
    """
    rng = random.Random(SEED)
    sqls, theme_of = defaultdict(set), {}
    for k in kept:
        sqls[k["template_id"]].add(" ".join(k["sql"].lower().split()))
        theme_of[k["template_id"]] = k["theme"]
    n_sql = {tid: len(v) for tid, v in sqls.items()}
    # Les gabarits très complexes (difficulté dominante « extra ») forment une strate à part,
    # pour que dev et test en contiennent aussi ; les autres sont stratifiés par thème.
    diff_count = defaultdict(Counter)
    for k in kept:
        diff_count[k["template_id"]][k["difficulty"]] += 1
    by_theme = defaultdict(list)
    for tid in sorted(theme_of):
        dominant = diff_count[tid].most_common(1)[0][0]
        by_theme["extra" if dominant == "extra" else theme_of[tid]].append(tid)
    assign = {}
    for theme, tids in sorted(by_theme.items()):
        rng.shuffle(tids)
        total = sum(n_sql[t] for t in tids)
        remaining = tids[:]
        for split in ("test", "dev"):
            target = SPLIT_RATIO[split] * total
            filled = 0
            for tid in list(remaining):
                if filled >= target:
                    break
                too_big = filled + n_sql[tid] > max(2 * target, 1)
                eval_share = (sum(n_sql[t] for t, a in assign.items() if t in tids and a != 'train') + n_sql[tid]) / total
                if too_big or eval_share > 0.45:
                    continue
                assign[tid] = split
                filled += n_sql[tid]
                remaining.remove(tid)
        for tid in remaining:
            assign[tid] = "train"
    return assign


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cands = instantiate()
    print(f"Candidats générés : {len(cands)} à partir de {len(T)} gabarits")

    kept, rejected = [], []
    seen_q = set()
    per_sql = Counter()
    with connect("readonly") as conn:
        conn.execute("SET statement_timeout = '15s'")
        conn.commit()
        # Les résultats de référence dépendent des règles métier en vigueur : on les enregistre.
        rules = dict(conn.execute("SELECT rule_key, value FROM rules.business_rules ORDER BY rule_key").fetchall())
        non_default = conn.execute("SELECT rule_key FROM rules.business_rules WHERE value <> default_value").fetchall()
        conn.commit()
        if non_default:
            raise SystemExit(f"Règles différentes des valeurs par défaut : {non_default}. Remettez-les avant de générer.")
        rules_version = hashlib.sha256(json.dumps(rules, sort_keys=True).encode()).hexdigest()[:12]
        for c in cands:
            if "{" in c["question"] or "}" in c["question"] or "{" in c["sql"]:
                rejected.append({**c, "reason": "accolade_non_remplacee"}); continue
            tree, err = static_check(c["sql"])
            if err:
                rejected.append({**c, "reason": err}); continue
            nq = norm_text(c["question"])
            if nq in seen_q:
                rejected.append({**c, "reason": "question_dupliquee"}); continue
            nsql = " ".join(c["sql"].lower().split())
            if per_sql[nsql] >= MAX_Q_PER_SQL:
                rejected.append({**c, "reason": "trop_de_paraphrases_pour_cette_requete"}); continue
            try:
                cols, rows, ms = execute(conn, c["sql"])
            except Exception as e:  # erreur d'exécution
                conn.rollback()
                rejected.append({**c, "reason": f"erreur_execution: {type(e).__name__}: {str(e).splitlines()[0][:150]}"}); continue
            if not rows:
                rejected.append({**c, "reason": "resultat_vide"}); continue
            if all(v is None for r in rows for v in r):
                rejected.append({**c, "reason": "resultat_null"}); continue
            if len(rows) > MAX_ROWS:
                rejected.append({**c, "reason": "resultat_trop_long"}); continue
            f = features(tree)
            ordered = top_level_order(tree)
            seen_q.add(nq)
            per_sql[nsql] += 1
            kept.append({
                **c,
                "difficulty": difficulty(f),
                "sql_features": {k: v for k, v in f.items() if k != "tables"},
                "tables": f["tables"],
                "order_matters": ordered,
                "result_columns": cols,
                "result_row_count": len(rows),
                "result_preview": [[to_json(v) for v in r] for r in rows[:5]],
                "result_hash": result_hash(rows, ordered),
                "exec_ms": round(ms, 1),
                "uses_business_rules": any(t.startswith(("kpi.", "rules.")) for t in f["tables"]),
                "rules_version": rules_version,
            })

    # Découpage et identifiants
    assign = split_templates(kept)
    # dev / test : une seule formulation par requête (pas de gonflement des scores)
    seen_eval_sql, filtered = set(), []
    for k in kept:
        if assign[k["template_id"]] != "train":
            nsql = " ".join(k["sql"].lower().split())
            if nsql in seen_eval_sql:
                rejected.append({**k, "reason": "paraphrase_retiree_de_dev_test"}); continue
            seen_eval_sql.add(nsql)
        filtered.append(k)
    kept = filtered
    kept.sort(key=lambda k: (k["template_id"], k["question"]))
    counters = Counter()
    for k in kept:
        k["split"] = assign[k["template_id"]]
        counters[k["template_id"]] += 1
        k["id"] = f"tel_{k['template_id'][1:]}_{counters[k['template_id']]:03d}"
        k["db_id"] = "telecom"

    field_order = ["id", "split", "db_id", "question", "sql", "template_id", "seeds", "theme", "difficulty", "paraphrase_type",
                   "tables", "sql_features", "order_matters", "slot_values", "result_columns",
                   "result_row_count", "result_preview", "result_hash", "exec_ms", "uses_business_rules", "rules_version"]
    by_split = defaultdict(list)
    for k in kept:
        by_split[k["split"]].append({f: k[f] for f in field_order})
    for name, rows in list(by_split.items()) + [("all", [r for s in ("train", "dev", "test") for r in by_split[s]])]:
        with (OUT / f"{name}.jsonl").open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    with (OUT / "rejected.jsonl").open("w", encoding="utf-8") as fh:
        for r in rejected:
            fh.write(json.dumps({k: r[k] for k in ("template_id", "question", "sql", "reason")}, ensure_ascii=False) + "\n")

    # Exports au format du projet
    exp_dir = OUT / "project_exports"
    exp_dir.mkdir(exist_ok=True)
    (exp_dir / "evaluation_dataset_test.json").write_text(json.dumps(
        [{"question": r["question"], "reference_sql": r["sql"]} for r in by_split["test"]], ensure_ascii=False, indent=2), encoding="utf-8")
    (exp_dir / "evaluation_dataset_dev.json").write_text(json.dumps(
        [{"question": r["question"], "reference_sql": r["sql"]} for r in by_split["dev"]], ensure_ascii=False, indent=2), encoding="utf-8")
    with (exp_dir / "rag_telecom_examples_train.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["question", "answer"])
        for r in by_split["train"]:
            w.writerow([r["question"], r["sql"]])
    with (exp_dir / "sft_train.jsonl").open("w", encoding="utf-8") as fh:
        for r in by_split["train"]:
            fh.write(json.dumps({"messages": [
                {"role": "user", "content": r["question"]},
                {"role": "assistant", "content": r["sql"]}]}, ensure_ascii=False) + "\n")

    # Contrôle : un gabarit paramétré dont toutes les instances donnent le même résultat
    # signale un paramètre ignoré par le SQL.
    hashes = defaultdict(set)
    for k in kept:
        if k["slot_values"]:
            hashes[k["template_id"]].add(k["result_hash"])
    suspects = sorted(tid for tid, hs in hashes.items() if len(hs) == 1 and sum(1 for k in kept if k["template_id"] == tid) > 1)

    # Statistiques
    stats = {
        "candidats": len(cands), "retenus": len(kept), "rejetes": len(rejected),
        "rejets_par_raison": Counter(r["reason"].split(":")[0] for r in rejected),
        "par_split": Counter(k["split"] for k in kept),
        "gabarits_par_split": Counter(assign.values()),
        "par_difficulte": Counter(k["difficulty"] for k in kept),
        "difficulte_par_split": {s: Counter(k["difficulty"] for k in kept if k["split"] == s) for s in ("train", "dev", "test")},
        "par_theme": Counter(k["theme"] for k in kept),
        "requetes_sql_distinctes": len({" ".join(k["sql"].lower().split()) for k in kept}),
        "tables_utilisees": Counter(t for k in kept for t in k["tables"]),
        "temps_execution_ms": {"median": sorted(k["exec_ms"] for k in kept)[len(kept) // 2],
                               "max": max(k["exec_ms"] for k in kept)},
        "gabarits_suspects_resultat_constant": suspects,
        "paires_dependant_des_regles": sum(k["uses_business_rules"] for k in kept),
        "version_regles": rules_version,
        "regles_metier": rules,
        "graines_gretel_couvertes": sorted({s for tpl in T for s in tpl["seeds"] if s.startswith("G")}),
        "graines_autres_couvertes": sorted({s for tpl in T for s in tpl["seeds"] if s.startswith("O")}),
    }
    (OUT / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2, default=dict), encoding="utf-8")
    print(json.dumps({k: v for k, v in stats.items() if k not in ("tables_utilisees", "graines_gretel_couvertes", "graines_autres_couvertes")},
                     ensure_ascii=False, indent=1, default=dict))
    print("Graines Gretel couvertes :", len(stats["graines_gretel_couvertes"]), "/ 100")


if __name__ == "__main__":
    main()
