"""TP6 : conformité des fichiers de conteneurisation (lecture seule, sans lancer Docker).

Le test de réception qui démarre réellement la pile est scripts/smoke_test.py.
"""
import re
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
DOCKERFILE = RACINE / "Dockerfile"
DOCKERIGNORE = RACINE / ".dockerignore"
COMPOSE = RACINE / "docker-compose.yml"


def lire(chemin: Path) -> str:
    assert chemin.exists(), f"{chemin.name} absent"
    return chemin.read_text(encoding="utf-8")


def instructions(texte: str) -> list[tuple[str, str]]:
    """(INSTRUCTION, arguments) du Dockerfile, lignes continuées par « \\ » recollées."""
    texte = re.sub(r"\\\s*\n", " ", texte)
    lignes = [ligne.strip() for ligne in texte.splitlines()]
    return [(ligne.split(None, 1)[0].upper(), (ligne.split(None, 1) + [""])[1])
            for ligne in lignes if ligne and not ligne.startswith("#")]


def etape_finale(chemin: Path = DOCKERFILE) -> list[tuple[str, str]]:
    instr = instructions(lire(chemin))
    debut = max(i for i, (nom, _) in enumerate(instr) if nom == "FROM")
    return instr[debut:]


def compose() -> dict:
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load(lire(COMPOSE))


# --- T1 / T2 -------------------------------------------------------------------------------

def test_gitignore_exclut_env():
    assert re.search(r"^\.env$", lire(RACINE / ".gitignore"), re.M)


def test_chemin_du_modele_configurable():
    assert 'os.getenv("MODEL_PATH"' in lire(RACINE / "api" / "model.py")


def test_env_example_variables_tp6():
    texte = lire(RACINE / ".env.example")
    for variable in ["API_PORT", "UI_PORT", "UVICORN_LOG_LEVEL"]:
        assert re.search(rf"^{variable}=", texte, re.M), variable


# --- T3 : .dockerignore ----------------------------------------------------------------------

@pytest.mark.parametrize("motif", [".env", ".venv", ".git", "models/"])
def test_dockerignore_exclut(motif):
    lignes = [ligne.strip() for ligne in lire(DOCKERIGNORE).splitlines()]
    assert motif in lignes


# --- T5 : Dockerfile v2 ----------------------------------------------------------------------

def test_cache_dependances_avant_code():
    instr = etape_finale()
    copies = [args for nom, args in instructions(lire(DOCKERFILE)) if nom == "COPY"]
    assert any("requirements" in c for c in copies)
    texte = lire(DOCKERFILE)
    assert texte.index("pip install") < texte.index("COPY api"), "pip install doit précéder COPY api"
    assert not any(args.startswith(". ") for nom, args in instr if nom == "COPY"), "pas de COPY . ."


def test_pip_sans_cache():
    assert "PIP_NO_CACHE_DIR=1" in lire(DOCKERFILE)


def test_utilisateur_non_root():
    users = [args for nom, args in etape_finale() if nom == "USER"]
    assert users and users[-1] not in ("root", "0")


def test_healthcheck_present():
    assert any(nom == "HEALTHCHECK" and "/health" in args for nom, args in etape_finale())


def test_commande_forme_exec():
    cmd = [args for nom, args in etape_finale() if nom == "CMD"]
    assert cmd and cmd[-1].startswith("["), "CMD en forme exec : [\"uvicorn\", ...]"


def test_ecoute_sur_toutes_les_interfaces():
    cmd = [args for nom, args in etape_finale() if nom == "CMD"][-1]
    assert '"0.0.0.0"' in cmd


def test_pas_de_secret_dans_le_dockerfile():
    texte = lire(DOCKERFILE)
    assert "API_KEYS" not in texte and "API_KEY=" not in texte


# --- T7 : construction en deux étapes ----------------------------------------------------------

def test_construction_en_deux_etapes():
    instr = instructions(lire(DOCKERFILE))
    assert sum(nom == "FROM" for nom, _ in instr) >= 2
    assert any(nom == "COPY" and "--from=" in args for nom, args in instr)


def test_interface_non_root_avec_healthcheck():
    finale = etape_finale(RACINE / "ui" / "Dockerfile")
    assert any(nom == "USER" for nom, _ in finale)
    assert any(nom == "HEALTHCHECK" for nom, _ in finale)


# --- T8 à T11 : docker-compose.yml -----------------------------------------------------------

def test_compose_services():
    services = compose()["services"]
    assert {"api", "ui", "mlflow"} <= set(services)


def test_compose_modele_monte_en_lecture_seule():
    api = compose()["services"]["api"]
    assert any(v.endswith(":/models:ro") for v in api["volumes"])
    assert api["environment"]["MODEL_PATH"].startswith("/models/")


def test_compose_env_file_et_port_configurable():
    api = compose()["services"]["api"]
    assert api["env_file"] == ".env"
    assert any("${API_PORT" in p for p in api["ports"])


def test_compose_ui_attend_api_saine():
    ui = compose()["services"]["ui"]
    assert ui["depends_on"]["api"]["condition"] == "service_healthy"


def test_compose_ui_joint_api_par_son_nom():
    assert compose()["services"]["ui"]["environment"]["API_URL"] == "http://api:8000"


def test_compose_mlflow_facultatif_avec_volume_nomme():
    donnees = compose()
    mlflow = donnees["services"]["mlflow"]
    assert mlflow["profiles"] == ["tracking"]
    assert "mlflow-data" in donnees["volumes"]
