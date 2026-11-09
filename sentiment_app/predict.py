"""Prédiction unitaire : la fonction que l'API appelle.

Usage :
  python -m sentiment_app "Livraison rapide, très satisfait"
  >>> from sentiment_app.predict import predict ; predict("texte")
"""
import os
import sys
from functools import lru_cache
from pathlib import Path

import joblib

MODELE = Path(__file__).resolve().parents[1] / "models" / "sentiment.joblib"


def chemin_modele() -> Path:
    """Emplacement du modèle : SENTIMENT_MODELE, sinon le chemin par défaut."""
    return Path(os.environ.get("SENTIMENT_MODELE", MODELE))


@lru_cache(maxsize=1)
def charger_modele():
    """Chargé une seule fois par processus, pas à chaque appel."""
    chemin = chemin_modele()
    if not chemin.exists():
        raise FileNotFoundError(f"{chemin} absent : lancez python src/train.py")
    return joblib.load(chemin)


def predict(texte: str) -> dict:
    """Renvoie {'label': 'positive'|'negative', 'score': float}."""
    if not isinstance(texte, str) or not texte.strip():
        raise ValueError("texte vide")
    pipeline = charger_modele()
    etiquette = pipeline.predict([texte])[0]
    score = float(pipeline.predict_proba([texte]).max())
    return {"label": etiquette, "score": round(score, 4)}


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    resultat = predict(" ".join(sys.argv[1:]))
    print(f"{resultat['label']} (confiance {resultat['score']:.0%})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
