import importlib
import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# TP7 : api.main ne crée pas le pipeline RAG pendant les tests (sinon chaque démarrage de l'API
# chargerait le modèle d'embedding). Le RAG a ses propres tests, dans tests/test_rag.py.
os.environ["RAG_ACTIF"] = "0"

# TP7 : tests/test_rag.py a besoin de chromadb, openai et sentence-transformers
# (requirements-rag.txt). Là où ils ne sont pas installés (CI), le fichier est ignoré.
collect_ignore: list[str] = []
if any(importlib.util.find_spec(m) is None for m in ("chromadb", "openai", "sentence_transformers")):
    collect_ignore.append("test_rag.py")


@pytest.fixture(scope="session")
def root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def cadrage_dir(root: Path) -> Path:
    return root / "docs" / "cadrage"

# TP 4 : scripts/verifier_livrable.py teste la roue INSTALLÉE. Comme pytest.ini met la racine
# dans sys.path, « import sentiment_app » trouverait les sources : on charge donc d'abord
# le paquet installé, en masquant la racine et src/ le temps de cet import.
if os.environ.get("VERIFICATION_LIVRABLE"):
    _chemins = sys.path[:]
    sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() not in (ROOT, ROOT / "src")]
    try:
        importlib.import_module("sentiment_app")
    finally:
        sys.path[:] = _chemins