#!/usr/bin/env python
"""Promotion (TP5) : le meilleur run devient la version « champion » du registre.

Cherche dans l'expérience sentiment-app le run terminé au meilleur f1_macro (tous les runs),
le compare au seuil promote.min_f1 de params.yaml, puis l'enregistre sous le nom « sentiment »
avec l'alias « champion ». Code de retour 0 si promu, 1 si refusé : une CI peut s'arrêter dessus.

Usage : python src/promote.py
"""
import sys
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))

from train import EXPERIENCE, uri_suivi  # noqa: E402

PARAMS = RACINE / "params.yaml"
NOM_MODELE = "sentiment"
ALIAS = "champion"


def meilleur_run(client, experience: str = EXPERIENCE):
    exp = client.get_experiment_by_name(experience)
    if exp is None:
        return None
    runs = client.search_runs([exp.experiment_id], filter_string="attributes.status = 'FINISHED'",
                              order_by=["metrics.f1_macro DESC"], max_results=1)
    return runs[0] if runs else None


def promouvoir(min_f1: float, tracking_uri: str | None = None, experience: str = EXPERIENCE,
               nom: str = NOM_MODELE) -> tuple[bool, str]:
    """Renvoie (promu, message)."""
    import mlflow
    from mlflow.tracking import MlflowClient

    mlflow.set_tracking_uri(tracking_uri or uri_suivi())
    client = MlflowClient()
    run = meilleur_run(client, experience)
    if run is None:
        return False, f"Refusé : aucun run terminé dans l'expérience {experience}"
    run_id = run.info.run_id
    f1 = run.data.metrics.get("f1_macro", 0.0)
    if f1 < min_f1:
        return False, f"Refusé : F1 {f1:.4f} < seuil {min_f1} (run {run_id})"

    # Un run déjà enregistré garde sa version : relancer promote.py ne crée pas de doublon.
    existantes = [v for v in client.search_model_versions(f"name='{nom}'") if v.run_id == run_id]
    if existantes:
        version = existantes[0].version
    else:
        version = mlflow.register_model(f"runs:/{run_id}/model", nom).version
    client.set_registered_model_alias(nom, ALIAS, version)
    return True, f"Promu : version {version} (F1 {f1:.4f}, run {run_id})"


def main() -> int:
    min_f1 = float(yaml.safe_load(PARAMS.read_text(encoding="utf-8"))["promote"]["min_f1"])
    promu, message = promouvoir(min_f1)
    print(message)
    return 0 if promu else 1


if __name__ == "__main__":
    raise SystemExit(main())
