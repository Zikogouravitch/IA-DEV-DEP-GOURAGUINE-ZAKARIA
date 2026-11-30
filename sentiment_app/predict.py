#!/usr/bin/env python
"""Prédiction unitaire : le cœur du paquet sentiment_app (TP2, typé au TP4, empaqueté au TP6).

Usage :
  python src/predict.py "Livraison rapide, très satisfait"
  python src/predict.py --registre "avis 1" "avis 2"   # TP5 : models:/sentiment@champion
  >>> from predict import predict ; predict("texte")
"""
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, TypedDict

import joblib

RACINE = Path(__file__).resolve().parents[1]


def chemin_modele() -> Path:
    """SENTIMENT_MODELE, ou MODEL_PATH (conteneur, TP6) ; sinon le modèle du dépôt ;
    sinon celui embarqué dans la roue (TP 4)."""
    for variable in ("SENTIMENT_MODELE", "MODEL_PATH"):
        if os.environ.get(variable):
            return Path(os.environ[variable])
    depot = RACINE / "models" / "sentiment.joblib"
    embarque = Path(__file__).resolve().parent / "modele" / "sentiment.joblib"
    return depot if depot.exists() or not embarque.exists() else embarque


MODELE = chemin_modele()


class Resultat(TypedDict):
    """Ce que renvoie predict() : l'étiquette du modèle et sa confiance (typé au TP4)."""

    label: str
    score: float


@lru_cache(maxsize=1)
def charger_modele() -> Any:
    """Chargé une seule fois par processus, pas à chaque appel."""
    if not MODELE.exists():
        raise FileNotFoundError(
            f"modèle introuvable : {MODELE}. Lancez python src/train.py, "
            "ou indiquez son chemin dans la variable SENTIMENT_MODELE"
        )
    return joblib.load(MODELE)


def predict(texte: str) -> Resultat:
    """Renvoie {'label': 'positive'|'negative', 'score': float}."""
    if not isinstance(texte, str) or not texte.strip():
        raise ValueError("texte vide")
    pipeline = charger_modele()
    etiquette = str(pipeline.predict([texte])[0])
    score = float(pipeline.predict_proba([texte]).max())
    return {"label": etiquette, "score": round(score, 4)}


def predire_registre(textes: list[str], uri: str = "models:/sentiment@champion") -> list[str]:
    """TP5 : charge le modèle désigné par l'alias champion du registre MLflow (import paresseux :
    le paquet reste utilisable sans MLflow)."""
    import mlflow
    import mlflow.sklearn

    if not os.environ.get("MLFLOW_TRACKING_URI"):
        mlflow.set_tracking_uri(f"sqlite:///{(RACINE / 'mlflow.db').as_posix()}")
    modele = mlflow.sklearn.load_model(uri)
    return [str(e) for e in modele.predict(textes)]


def main() -> int:
    args = sys.argv[1:]
    registre = "--registre" in args
    args = [a for a in args if a != "--registre"]
    if not args:
        print(__doc__)
        return 2
    if registre:
        for etiquette, texte in zip(predire_registre(args), args, strict=True):
            print(f"{etiquette}\t{texte}")
        return 0
    resultat = predict(" ".join(args))
    print(f"{resultat['label']} (confiance {resultat['score']:.0%})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
