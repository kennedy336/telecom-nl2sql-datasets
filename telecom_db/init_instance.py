"""Crée l'instance PostgreSQL dédiée au projet (à lancer une seule fois, avant build_database.py).

- génère telecom_db/db.env avec des mots de passe aléatoires, s'il n'existe pas ;
- initialise un cluster dans telecom_db/pgdata (superutilisateur pgadmin, scram-sha-256) ;
- l'écoute est limitée à localhost, sur le port de db.env (5433 par défaut), pour ne
  jamais toucher un serveur PostgreSQL déjà installé sur 5432 ;
- démarre l'instance.

Usage : python telecom_db/init_instance.py [--pg-bin "C:\\Program Files\\PostgreSQL\\19\\bin"]
"""
from __future__ import annotations

import argparse
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_BIN = os.environ.get("PG_BIN", r"C:\Program Files\PostgreSQL\19\bin")


def ensure_env(env_file: Path, port: int) -> dict[str, str]:
    if not env_file.exists():
        pw = {k: secrets.token_urlsafe(18) for k in ("ADMIN", "OWNER", "READONLY")}
        env_file.write_text(
            "# Connexion à la base télécom de démonstration (instance locale dédiée)\n"
            "# Fichier local : ne pas partager ni versionner.\n"
            f"PGHOST=localhost\nPGPORT={port}\nPGDATABASE=telecom\n"
            f"ADMIN_USER=pgadmin\nADMIN_PASSWORD={pw['ADMIN']}\n"
            f"OWNER_USER=telecom_owner\nOWNER_PASSWORD={pw['OWNER']}\n"
            f"READONLY_USER=telecom_readonly\nREADONLY_PASSWORD={pw['READONLY']}\n",
            encoding="utf-8")
        print(f"Mots de passe générés dans {env_file}")
    return dict(line.split("=", 1) for line in env_file.read_text(encoding="utf-8").splitlines()
                if "=" in line and not line.startswith("#"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pg-bin", type=Path, default=Path(DEFAULT_BIN))
    parser.add_argument("--data-dir", type=Path, default=HERE / "pgdata")
    parser.add_argument("--env-file", type=Path, default=HERE / "db.env")
    parser.add_argument("--port", type=int, default=5433)
    args = parser.parse_args()

    env = ensure_env(args.env_file, args.port)
    port = int(env.get("PGPORT", args.port))
    exe = lambda name: str(args.pg_bin / (name + (".exe" if os.name == "nt" else "")))  # noqa: E731
    if not Path(exe("initdb")).exists():
        sys.exit(f"initdb introuvable dans {args.pg_bin} : indiquez --pg-bin")
    if (args.data_dir / "PG_VERSION").exists():
        print(f"Cluster déjà présent dans {args.data_dir} : initialisation ignorée.")
    else:
        # Le mot de passe passe par un fichier temporaire, jamais par la ligne de commande
        with tempfile.TemporaryDirectory() as tmp:
            pwfile = Path(tmp) / "pw"
            pwfile.write_text(env["ADMIN_PASSWORD"], encoding="utf-8")
            subprocess.run([exe("initdb"), "-D", str(args.data_dir), "-U", env.get("ADMIN_USER", "pgadmin"),
                            f"--pwfile={pwfile}", "-A", "scram-sha-256", "-E", "UTF8", "--no-instructions"],
                           check=True, stdout=subprocess.DEVNULL)
        with (args.data_dir / "postgresql.conf").open("a", encoding="utf-8") as fh:
            fh.write(f"\n# Projet NL2SQL télécom\nport = {port}\nlisten_addresses = 'localhost'\n"
                     "timezone = 'Africa/Kinshasa'\n")
        print(f"Cluster créé dans {args.data_dir} (port {port}, localhost uniquement).")
    log = args.data_dir.parent / f"{args.data_dir.name}.log"
    status = subprocess.run([exe("pg_ctl"), "-D", str(args.data_dir), "status"], capture_output=True)
    if status.returncode == 0:
        print("Instance déjà démarrée.")
    else:
        subprocess.run([exe("pg_ctl"), "-D", str(args.data_dir), "-l", str(log), "-w", "start"], check=True,
                       stdout=subprocess.DEVNULL)
        print("Instance démarrée. Étape suivante : python telecom_db/build_database.py")


if __name__ == "__main__":
    main()
