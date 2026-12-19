"""Taille du compartiment R2 scientifique -> data/stockage_r2.json.

Lecture seule (liste des objets). Le dépôt est public : on ne publie que la taille et le nombre de
fichiers, jamais le nom du compartiment, les clés des objets ni un secret.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

SORTIE = Path(__file__).resolve().parent.parent / "data" / "stockage_r2.json"
NOMS = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")


def mesurer(s3, bucket):
    octets = fichiers = 0
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for o in page.get("Contents", []):
            octets += o["Size"]
            fichiers += 1
    return octets, fichiers


def enregistrer(octets, fichiers, sortie=SORTIE, jour=None):
    """N'écrit que si la mesure change. `depuis` = jour où cette valeur est apparue."""
    avant = json.loads(sortie.read_text(encoding="utf-8")) if sortie.exists() else {}
    if (avant.get("octets"), avant.get("fichiers")) == (octets, fichiers):
        return False
    jour = jour or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    sortie.write_text(json.dumps({"schema": 1, "octets": octets, "fichiers": fichiers, "depuis": jour}, indent=1) + "\n", encoding="utf-8")
    return True


def main():
    manque = [n for n in NOMS if not os.getenv(n)]
    if manque:
        sys.exit("Configuration absente : " + ", ".join(manque))
    import boto3
    from botocore.config import Config
    s3 = boto3.client(
        "s3", endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        region_name="auto", config=Config(connect_timeout=10, read_timeout=30, retries={"total_max_attempts": 3}))
    try:
        octets, fichiers = mesurer(s3, os.environ["R2_BUCKET"])
    except Exception as e:  # le message complet pourrait contenir l'adresse du compte
        code = getattr(e, "response", {}).get("Error", {}).get("Code", "")
        sys.exit(f"Mesure R2 impossible : {type(e).__name__} {code}".strip())
    change = enregistrer(octets, fichiers)
    print(f"{fichiers} fichiers, {octets} octets.", "Mis à jour." if change else "Aucun changement.")


if __name__ == "__main__":
    main()
