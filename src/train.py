#!/usr/bin/env python
"""Entraîne et sauvegarde le modèle de sentiment.

Usage :
  python src/train.py              # jeu de démonstration (data/demo_reviews.csv)
  python src/train.py --allocine   # vrai jeu public : 20 000 avis Allociné
  python src/train.py --pipeline   # TP5 : étape « train » de DVC (params.yaml, data/prepared, MLflow)

Produit : models/sentiment.joblib et models/metrics.json
"""
import argparse
import json
import os
from datetime import date
from pathlib import Path

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

RACINE = Path(__file__).resolve().parents[1]
DEMO = RACINE / "data" / "demo_reviews.csv"
PREPARE = RACINE / "data" / "prepared"
PARAMS = RACINE / "params.yaml"
URL_ALLOCINE = (
    "https://huggingface.co/datasets/tblard/allocine/resolve/main/"
    "allocine/validation-00000-of-00001.parquet"
)
MODELE = RACINE / "models" / "sentiment.joblib"
METRIQUES = RACINE / "models" / "metrics.json"
SEUIL_F1 = 0.85
GRAINE = 42
EXPERIENCE = "sentiment-app"
# Valeurs de référence de params.yaml, recopiées pour le mode sans PyYAML (CI) ;
# tests/test_tp5_pipeline.py vérifie qu'elles restent identiques à params.yaml.
REFERENCE = {"test_size": 0.25, "seed": 42, "ngram_max": 3, "min_df": 1}


def charger(allocine: bool) -> tuple[pd.DataFrame, str]:
    if allocine:
        df = pd.read_parquet(URL_ALLOCINE)
        df["label"] = df["label"].map({0: "negative", 1: "positive"})
        return df[["review", "label"]].dropna(), "allocine"
    if not DEMO.exists():
        raise SystemExit("data/demo_reviews.csv absent : lancez d'abord python src/make_demo.py")
    return pd.read_csv(DEMO), "demo"


def construire_pipeline(ngram_max: int = 2, min_df: int = 2, seed: int = GRAINE) -> Pipeline:
    """Vectoriseur et modèle dans un seul objet : la même transformation
    s'applique forcément à l'entraînement et en production."""
    return Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, ngram_max), min_df=min_df, sublinear_tf=True)),
        ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=seed)),
    ])


def evaluer(pipeline: Pipeline, X_test, y_test) -> dict:
    """Rapport de classification du jeu de test, sous forme de dictionnaire."""
    return classification_report(y_test, pipeline.predict(X_test), output_dict=True, zero_division=0)


def ecrire_sorties(pipeline: Pipeline, metriques: dict, modele: Path = MODELE,
                   fichier_metriques: Path = METRIQUES) -> None:
    modele.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, modele)
    fichier_metriques.write_text(json.dumps(metriques, indent=2, ensure_ascii=False) + "\n",
                                 encoding="utf-8")


def metriques_de(rapport: dict, source: str, n_train: int, n_test: int, **extra) -> dict:
    return {
        "source": source,
        "date": date.today().isoformat(),
        "n_train": n_train,
        "n_test": n_test,
        "f1_macro": round(rapport["macro avg"]["f1-score"], 4),
        "accuracy": round(rapport["accuracy"], 4),
        "recall_negative": round(rapport["negative"]["recall"], 4),
        "seuil_f1": SEUIL_F1,
        **extra,
    }


# --- TP5 : étape « train » du pipeline DVC, tracée par MLflow -------------------------------

def uri_suivi() -> str:
    """MLFLOW_TRACKING_URI si défini, sinon mlflow.db à la racine (jamais un second mlflow.db ailleurs)."""
    return os.environ.get("MLFLOW_TRACKING_URI") or f"sqlite:///{(RACINE / 'mlflow.db').as_posix()}"


def entrainer_pipeline(train: pd.DataFrame, test: pd.DataFrame, ngram_max: int, min_df: int,
                       seed: int) -> tuple[Pipeline, dict]:
    """Entraîne sur train, évalue sur test ; renvoie le modèle et ses métriques."""
    pipeline = construire_pipeline(ngram_max, min_df, seed)
    pipeline.fit(train["review"], train["label"])
    rapport = evaluer(pipeline, test["review"], test["label"])
    metriques = metriques_de(rapport, "demo-prepared", len(train), len(test),
                             ngram_max=ngram_max, min_df=min_df, seed=seed,
                             vocabulaire=len(pipeline.named_steps["tfidf"].vocabulary_))
    return pipeline, metriques


def journaliser_mlflow(pipeline: Pipeline, metriques: dict, params: dict,
                       fichier_metriques: Path, tracking_uri: str | None = None) -> str:
    """Un run MLflow : paramètres, métrique f1_macro, metrics.json et le modèle. Renvoie l'id du run."""
    import mlflow
    import mlflow.sklearn

    mlflow.set_tracking_uri(tracking_uri or uri_suivi())
    mlflow.set_experiment(EXPERIENCE)
    with mlflow.start_run(run_name=f"tfidf-logreg-ngram{params['ngram_max']}") as run:
        mlflow.log_params(params)
        mlflow.log_metric("f1_macro", metriques["f1_macro"])
        mlflow.log_metric("accuracy", metriques["accuracy"])
        mlflow.log_artifact(str(fichier_metriques))
        mlflow.sklearn.log_model(pipeline, artifact_path="model")
        return run.info.run_id


def main_pipeline() -> int:
    import yaml

    params = yaml.safe_load(PARAMS.read_text(encoding="utf-8"))["train"]
    train = pd.read_csv(PREPARE / "train.csv")
    test = pd.read_csv(PREPARE / "test.csv")
    pipeline, metriques = entrainer_pipeline(train, test, params["ngram_max"], params["min_df"],
                                             params["seed"])
    ecrire_sorties(pipeline, metriques)
    run_id = journaliser_mlflow(pipeline, metriques, params, METRIQUES)
    print(f"F1 macro (test) : {metriques['f1_macro']:.4f} | run MLflow : {run_id}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allocine", action="store_true", help="utiliser le jeu public Allociné")
    parser.add_argument("--pipeline", action="store_true",
                        help="TP5 : lire params.yaml et data/prepared, tracer le run dans MLflow")
    args = parser.parse_args()
    if args.pipeline:
        return main_pipeline()

    df, source = charger(args.allocine)
    print(f"Source : {source}, {len(df)} avis ({(df.label == 'negative').sum()} négatifs)")

    if args.allocine:
        # Découper AVANT toute transformation : sinon le jeu de test fuite dans l'entraînement
        X_train, X_test, y_train, y_test = train_test_split(
            df["review"], df["label"], test_size=0.2, random_state=GRAINE, stratify=df["label"]
        )
        pipeline = construire_pipeline()
    else:
        # TP5 : même nettoyage, même découpage et mêmes paramètres que le pipeline DVC
        # (params.yaml) : la CI, qui lance ce mode, obtient le même modèle que dvc repro.
        from prepare import decouper, nettoyer

        train_df, test_df = decouper(nettoyer(df), REFERENCE["test_size"], REFERENCE["seed"])
        X_train, y_train = train_df["review"], train_df["label"]
        X_test, y_test = test_df["review"], test_df["label"]
        pipeline = construire_pipeline(REFERENCE["ngram_max"], REFERENCE["min_df"], REFERENCE["seed"])
    print(f"{len(X_train)} avis d'entraînement, {len(X_test)} de test")

    pipeline.fit(X_train, y_train)
    print(f"Vocabulaire : {len(pipeline.named_steps['tfidf'].vocabulary_)} termes")

    rapport = evaluer(pipeline, X_test, y_test)
    f1 = rapport["macro avg"]["f1-score"]
    print(f"F1 macro sur le jeu de test : {f1:.3f} (seuil {SEUIL_F1})")

    ecrire_sorties(pipeline, metriques_de(rapport, source, len(X_train), len(X_test)))
    print(f"Modèle : {MODELE.relative_to(RACINE)}")
    print(f"Métriques : {METRIQUES.relative_to(RACINE)} (versionné dans Git, contrairement au modèle)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
