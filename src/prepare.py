#!/usr/bin/env python
"""Étape « prepare » du pipeline DVC (TP5) : nettoyer puis découper.

Lit data/demo_reviews.csv, supprime les avis vides et les doublons,
puis découpe de façon stratifiée selon prepare.seed et prepare.test_size (params.yaml).

Usage : python src/prepare.py
Produit : data/prepared/train.csv et data/prepared/test.csv
"""
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

RACINE = Path(__file__).resolve().parents[1]
SOURCE = RACINE / "data" / "demo_reviews.csv"
SORTIE = RACINE / "data" / "prepared"
PARAMS = RACINE / "params.yaml"


def nettoyer(df: pd.DataFrame) -> pd.DataFrame:
    """Retire les avis vides (ou faits d'espaces) et les doublons exacts."""
    df = df.dropna(subset=["review", "label"]).copy()
    df["review"] = df["review"].astype(str).str.strip()
    df = df[df["review"] != ""]
    return df.drop_duplicates(subset=["review"]).reset_index(drop=True)


def decouper(df: pd.DataFrame, test_size: float, seed: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Découpage stratifié : chaque classe garde la même proportion dans les deux parties."""
    train, test = train_test_split(df, test_size=test_size, random_state=seed, stratify=df["label"])
    return train.reset_index(drop=True), test.reset_index(drop=True)


def main() -> int:
    import yaml  # importé ici : src/train.py réutilise nettoyer() et decouper() sans PyYAML (CI)

    params = yaml.safe_load(PARAMS.read_text(encoding="utf-8"))["prepare"]
    df = nettoyer(pd.read_csv(SOURCE))
    train, test = decouper(df, params["test_size"], params["seed"])
    SORTIE.mkdir(parents=True, exist_ok=True)
    train.to_csv(SORTIE / "train.csv", index=False)
    test.to_csv(SORTIE / "test.csv", index=False)
    print(f"train : {len(train)} avis, test : {len(test)} avis -> {SORTIE.relative_to(RACINE)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
