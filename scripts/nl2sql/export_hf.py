"""Exporte le dataset au format Parquet pour Hugging Face.

Les fichiers JSON Lines de dataset/output/ restent la référence. Certains champs
mélangent les types d'une ligne à l'autre (aperçu des résultats, valeurs des
emplacements) : Arrow ne peut pas les typer, et la visionneuse de Hugging Face
échoue. Ces champs sont donc écrits ici sous forme de texte JSON.

Sorties (dossier dataset/hf/) :
- pairs/{train,validation,test}.parquet : paires question/SQL (validation = dev)
- followups/{train,validation,test}.parquet : dialogues de suivi

Usage : python scripts/nl2sql/export_hf.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "dataset" / "output"
OUT = ROOT / "dataset" / "hf"
SPLITS = {"train": "train", "dev": "validation", "test": "test"}
JSON_TEXT_FIELDS = ("slot_values", "result_preview")


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def as_json_text(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def pair_row(row: dict) -> dict:
    out = dict(row)
    for field in JSON_TEXT_FIELDS:
        out[field] = as_json_text(row[field])
    return out


def followup_row(row: dict) -> dict:
    out = dict(row)
    out["turns"] = [{**turn, "result_preview": as_json_text(turn["result_preview"])} for turn in row["turns"]]
    return out


def write(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), path, compression="zstd")
    print(f"{path.relative_to(ROOT).as_posix()} : {len(rows)} lignes")


def main() -> None:
    followups = read_jsonl(SRC / "followups.jsonl")
    for src_split, hf_split in SPLITS.items():
        pairs = [pair_row(r) for r in read_jsonl(SRC / f"{src_split}.jsonl")]
        write(pairs, OUT / "pairs" / f"{hf_split}.parquet")
        dialogs = [followup_row(r) for r in followups if r["split"] == src_split]
        write(dialogs, OUT / "followups" / f"{hf_split}.parquet")


if __name__ == "__main__":
    main()
