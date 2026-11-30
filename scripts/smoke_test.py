#!/usr/bin/env python
"""Test de réception du TP6 : démarre la pile Docker Compose et la vérifie de bout en bout.

Usage :
  python scripts/smoke_test.py             # build, up --wait, 9 vérifications, down
  python scripts/smoke_test.py --keep      # laisse la pile démarrée
  python scripts/smoke_test.py --no-build  # réutilise les images existantes
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
API = f"http://localhost:{os.environ.get('API_PORT', '8000')}"
UI = f"http://localhost:{os.environ.get('UI_PORT', '8501')}"
IMAGE_API = "sentiment-api:tp6"


def compose(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", "compose", *args], cwd=RACINE, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", check=check)


def http(methode: str, url: str, corps: dict | None = None) -> tuple[int, dict | str]:
    donnees = json.dumps(corps).encode("utf-8") if corps is not None else None
    requete = urllib.request.Request(url, data=donnees, method=methode,
                                     headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(requete, timeout=10) as r:
            texte = r.read().decode("utf-8")
            statut = r.status
    except urllib.error.HTTPError as e:
        texte, statut = e.read().decode("utf-8"), e.code
    try:
        return statut, json.loads(texte)
    except ValueError:
        return statut, texte


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--no-build", action="store_true")
    args = parser.parse_args()

    resultats: list[tuple[str, bool, str]] = []

    def verifier(nom: str, ok: bool, detail: str = "") -> None:
        resultats.append((nom, ok, detail))
        print(f"[{'OK' if ok else 'ÉCHEC'}] {nom}" + (f" : {detail}" if detail else ""), flush=True)

    up = ["up", "-d", "--wait", "--wait-timeout", "120"] + ([] if args.no_build else ["--build"])
    demarrage = compose(*up, check=False)
    verifier("démarrage (up --wait)", demarrage.returncode == 0, demarrage.stderr.strip()[-200:]
             if demarrage.returncode else "api et ui healthy")
    try:
        statut, sante = http("GET", f"{API}/health")
        verifier("/health répond 200", statut == 200, str(sante))
        verifier("modèle chargé", isinstance(sante, dict) and sante.get("status") == "OK"
                 and bool(sante.get("model")), str(sante))

        for texte, attendu in [("Livraison rapide, produit conforme, très satisfait", "POSITIVE"),
                               ("Produit cassé et service injoignable, à fuir", "NEGATIVE")]:
            statut, rep = http("POST", f"{API}/predict", {"text": texte})
            label = rep.get("label") if isinstance(rep, dict) else rep
            verifier(f"/predict {attendu.lower()}", statut == 200 and label == attendu, f"{statut} {label}")

        statut, _ = http("POST", f"{API}/predict", {"text": "   "})
        verifier("texte vide refusé (422)", statut == 422, str(statut))

        statut, rep = http("GET", f"{UI}/_stcore/health")
        verifier("interface Streamlit", statut == 200, str(rep).strip())

        uid = compose("exec", "-T", "api", "id", "-u", check=False).stdout.strip()
        verifier("utilisateur non root", uid not in ("", "0"), f"uid={uid}")

        absent = subprocess.run(["docker", "run", "--rm", "--entrypoint", "sh", IMAGE_API, "-c",
                                 "test ! -e /app/.env"], capture_output=True, check=False)
        verifier("aucun .env dans l'image", absent.returncode == 0)
    finally:
        if not args.keep:
            compose("down", check=False)

    reussies = sum(ok for _, ok, _ in resultats)
    print(f"\nRésultat : {reussies}/{len(resultats)} vérifications réussies")
    return 0 if reussies == len(resultats) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    raise SystemExit(main())
