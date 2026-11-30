"""TP5 : pipeline DVC (prepare, train), suivi MLflow, promotion et cohérence des fichiers.

Chaque test MLflow utilise une base SQLite et un dossier d'artefacts temporaires :
ni mlflow.db ni le registre du projet ne sont modifiés.
"""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

# La CI n'installe ni PyYAML ni MLflow : ces tests y sont ignorés, pas en échec.
yaml = pytest.importorskip("yaml")
mlflow = pytest.importorskip("mlflow")

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))

import prepare  # noqa: E402
import train  # noqa: E402


def jeu(n: int = 40) -> pd.DataFrame:
    pos = [f"Produit excellent et livraison rapide numero {i}" for i in range(n // 2)]
    neg = [f"Produit casse et service injoignable numero {i}" for i in range(n // 2)]
    return pd.DataFrame({"review": pos + neg, "label": ["positive"] * (n // 2) + ["negative"] * (n // 2)})


# --- prepare ---------------------------------------------------------------------------------

def test_nettoyer_retire_vides_et_doublons():
    df = pd.DataFrame({"review": ["a", "a", "  ", None, "b"], "label": ["positive"] * 5})
    assert list(prepare.nettoyer(df)["review"]) == ["a", "b"]


def test_decouper_stratifie_sans_recouvrement():
    df = jeu(40)
    tr, te = prepare.decouper(df, 0.25, 42)
    assert len(te) == 10 and len(tr) == 30
    assert set(tr["review"]).isdisjoint(te["review"])
    assert (te["label"] == "negative").sum() == 5


# --- train ---------------------------------------------------------------------------------

def test_entrainer_f1_dans_intervalle():
    tr, te = prepare.decouper(jeu(), 0.25, 42)
    _, m = train.entrainer_pipeline(tr, te, ngram_max=1, min_df=1, seed=42)
    assert 0.0 <= m["f1_macro"] <= 1.0
    for cle in ["source", "f1_macro", "accuracy", "recall_negative", "n_train", "n_test"]:
        assert cle in m


def test_ngram_max_agrandit_le_vocabulaire():
    tr, te = prepare.decouper(jeu(), 0.25, 42)
    _, m1 = train.entrainer_pipeline(tr, te, ngram_max=1, min_df=1, seed=42)
    _, m2 = train.entrainer_pipeline(tr, te, ngram_max=2, min_df=1, seed=42)
    assert m2["vocabulaire"] > m1["vocabulaire"]


@pytest.fixture
def suivi(tmp_path):
    """Base MLflow temporaire, expérience créée avec un dossier d'artefacts temporaire."""
    uri = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    mlflow.set_tracking_uri(uri)
    mlflow.create_experiment(train.EXPERIENCE, artifact_location=(tmp_path / "art").as_uri())
    yield uri
    mlflow.set_tracking_uri(None)


def lancer_run(uri, tmp_path, ngram_max):
    tr, te = prepare.decouper(jeu(), 0.25, 42)
    pipeline, m = train.entrainer_pipeline(tr, te, ngram_max=ngram_max, min_df=1, seed=42)
    fichier = tmp_path / f"metrics{ngram_max}.json"
    train.ecrire_sorties(pipeline, m, tmp_path / f"m{ngram_max}.joblib", fichier)
    params = {"seed": 42, "ngram_max": ngram_max, "min_df": 1}
    return train.journaliser_mlflow(pipeline, m, params, fichier, uri), m


def test_run_mlflow_complet(suivi, tmp_path):
    run_id, m = lancer_run(suivi, tmp_path, 1)
    run = mlflow.tracking.MlflowClient().get_run(run_id)
    assert run.info.status == "FINISHED"
    assert run.data.params["ngram_max"] == "1"
    assert run.data.metrics["f1_macro"] == pytest.approx(m["f1_macro"])
    modele = mlflow.sklearn.load_model(f"runs:/{run_id}/model")
    assert set(modele.classes_) == {"positive", "negative"}


# --- promote ---------------------------------------------------------------------------------

def test_promotion_acceptee_pose_l_alias(suivi, tmp_path):
    import promote

    lancer_run(suivi, tmp_path, 1)
    promu, message = promote.promouvoir(0.0, suivi)
    assert promu and message.startswith("Promu")
    version = mlflow.tracking.MlflowClient().get_model_version_by_alias("sentiment", "champion")
    assert str(version.version) == "1"
    # Relancer ne crée pas de seconde version
    promote.promouvoir(0.0, suivi)
    assert len(mlflow.tracking.MlflowClient().search_model_versions("name='sentiment'")) == 1


def test_promotion_refusee_sous_le_seuil(suivi, tmp_path):
    import promote

    lancer_run(suivi, tmp_path, 1)
    promu, message = promote.promouvoir(1.01, suivi)
    assert not promu and message.startswith("Refusé")


# --- cohérence dvc.yaml / params.yaml / scripts ----------------------------------------------

def test_dvc_yaml_coherent_avec_params():
    dvc = yaml.safe_load((RACINE / "dvc.yaml").read_text(encoding="utf-8"))["stages"]
    params = yaml.safe_load((RACINE / "params.yaml").read_text(encoding="utf-8"))
    assert set(dvc) == {"prepare", "train"}
    for etape in dvc.values():
        for p in etape["params"]:
            section, cle = p.split(".")
            assert cle in params[section], p
        for dep in etape["deps"]:
            assert (RACINE / dep).exists() or dep.startswith("data/"), dep
    assert "promote" in params and 0 < params["promote"]["min_f1"] <= 1


def test_reference_de_train_identique_a_params():
    """python src/train.py (lancé par la CI) doit entraîner le même modèle que dvc repro."""
    params = yaml.safe_load((RACINE / "params.yaml").read_text(encoding="utf-8"))
    assert train.REFERENCE == {"test_size": params["prepare"]["test_size"],
                               "seed": params["train"]["seed"],
                               "ngram_max": params["train"]["ngram_max"],
                               "min_df": params["train"]["min_df"]}
    assert params["prepare"]["seed"] == params["train"]["seed"]


def test_metrics_json_hors_cache_dvc():
    dvc = yaml.safe_load((RACINE / "dvc.yaml").read_text(encoding="utf-8"))["stages"]
    assert dvc["train"]["metrics"] == [{"models/metrics.json": {"cache": False}}]
    json.loads((RACINE / "models" / "metrics.json").read_text(encoding="utf-8"))
