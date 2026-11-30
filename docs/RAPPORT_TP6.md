# TP6 : conteneurisation de l'API et déploiement avec Docker Compose, rapport

Poste : Windows 11, PowerShell, Docker Desktop (moteur Linux 29.1.3, Compose v2.40.3).

## Adaptations au dépôt

| Écart avec la marche à suivre | Raison |
|---|---|
| Modèle `models/sentiment.joblib` (pas `model.joblib`), `MODEL_PATH=/models/sentiment.joblib` | Nom du modèle produit par le pipeline DVC du TP5 |
| `COPY sentiment_app ./sentiment_app` en plus de `COPY api ./api` | L'API importe `sentiment_app.predict` (paquet du TP6 packaging) |
| `requirements-api.txt` et `requirements-ui.txt` au lieu de `requirements.txt` | `requirements.txt` contient MLflow, DVC, Streamlit et `sentence-transformers` (donc `torch`) : plus de 2 Go inutiles dans l'image de l'API |
| `env_file: .env` aussi pour `ui` | L'interface appelle `/v1` avec la clé `API_KEY` lue dans `.env` |
| `.dockerignore` complété (`installateur/`, `mlruns/`, `mlflow.db`, `java/`, `web/`…) | Dossiers lourds propres à ce dépôt |
| `MODEL_PATH` lu par `sentiment_app.predict.chemin_modele()` et journalisé par `api/model.py` | Le chargement du modèle se fait dans le paquet, pas dans `api/model.py` |

## Mesures

### T3 : contexte de construction

| | Contexte transféré |
|---|---|
| Sans `.dockerignore` | **2,65 Go** en 212 s (`.venv`, `installateur/`, `.git`…) |
| Avec `.dockerignore` | **2,5 ko** |

Sans `.dockerignore`, l'image contenait `/app/.env` (14 lignes, dont les clés d'API), `.venv`, `.git`, `mlflow.db`.

### T4, T5, T7 : tailles et temps de construction

| Image | Taille | À froid (`--no-cache`) | Sans changement | Après modification du code | Après modification des dépendances |
|---|---|---|---|---|---|
| v1 (`COPY . .` puis `pip install`) | 760 Mo (couche `pip install` : 407 Mo) | 72,9 s | 4,7 s | **65,8 s** | n.m. |
| v2 (dépendances avant le code, non root, `HEALTHCHECK`) | **590 Mo** | 55,3 s | n.m. | **8,9 s** | 36,1 s |
| v3 (deux étapes) | 607 Mo | n.m. | n.m. | n.m. | n.m. |

n.m. : non mesuré.

### T6 : conteneur lancé à la main

```text
{"status":"OK","model":"tfidf-logreg (TP2, models/sentiment.joblib)"}
{"label":"POSITIVE","score":0.6571,"text":"Excellent produit je recommande vivement"}
uid=10001(appuser) gid=10001(appuser) groups=10001(appuser)
healthy
INFO:     Modèle chargé depuis /models/sentiment.joblib
```

- Panne 1 (sans volume) : `FileNotFoundError: modèle introuvable : /models/sentiment.joblib`, puis arrêt du conteneur.
- Panne 2 (`--host 127.0.0.1`) : conteneur `Up`, mais `curl` échoue (code 52, réponse vide).

### T9 : expérience `service_healthy`

Prédiction : l'API ne devient jamais `healthy`, donc `ui` ne démarre pas. Observé :

```text
dependency failed to start: container sentiment-app-api-1 is unhealthy
SERVICE   STATUS
api       Up Less than a second (health: starting)    (redémarre en boucle)
ui        Created
api-1  | FileNotFoundError: modèle introuvable : /models/absent.joblib ...
api-1  | ERROR:    Application startup failed. Exiting.
```

### T10 : `UVICORN_LOG_LEVEL=warning`

`Container sentiment-app-api-1 Recreate` ; 0 ligne `GET /health` dans les journaux ; `env` : `MODEL_PATH=/models/sentiment.joblib`, `UVICORN_LOG_LEVEL=warning`. Après restauration de `.env`, les journaux d'accès reviennent.

### T11 : profil `tracking`

Sans profil, `docker compose ps` ne montre que `api` et `ui`. Avec `--profile tracking`, MLflow répond `200` après environ 8 s. Après `down`, le volume `sentiment-app_mlflow-data` existe toujours.

### T12 : test de réception et tests

```text
[OK] démarrage (up --wait) : api et ui healthy
[OK] /health répond 200 : {'status': 'OK', 'model': 'tfidf-logreg (TP2, models/sentiment.joblib)'}
[OK] modèle chargé : {'status': 'OK', 'model': 'tfidf-logreg (TP2, models/sentiment.joblib)'}
[OK] /predict positive : 200 POSITIVE
[OK] /predict negative : 200 NEGATIVE
[OK] texte vide refusé (422) : 422
[OK] interface Streamlit : ok
[OK] utilisateur non root : uid=10001
[OK] aucun .env dans l'image

Résultat : 9/9 vérifications réussies
```

`pytest -q` : 162 passed, 1 skipped, 1 xfailed (dont 22 tests de conformité TP6). `ruff check .` : aucune remarque.

## Réponses aux questions

**Q1. Pourquoi un `.dockerignore` ?**
Tout le dossier passé à `docker build` (le contexte) est envoyé au moteur. Sans filtre : 2,65 Go et 212 s de transfert, et surtout `COPY . .` a mis dans l'image `.env` (les clés d'API), `.git` et `mlflow.db`. Toute personne qui récupère l'image peut les lire avec `docker run ... ls -a /app`. Le `.dockerignore` réduit le contexte à 2,5 ko et empêche ces fuites.

**Q2. Pourquoi copier `requirements-api.txt` et installer les dépendances avant de copier le code ?**
Chaque instruction produit une couche ; si un fichier copié change, cette couche et toutes les suivantes sont reconstruites. En v1, `COPY . .` précède `pip install` : un simple commentaire dans `api/main.py` réinstalle tout (65,8 s). En v2, la couche `pip install` ne dépend que de `requirements-api.txt` : modifier le code ne reconstruit que `COPY api` (8,9 s) ; seule une modification des dépendances relance l'installation (36,1 s).

**Q3. La construction en deux étapes (v3) réduit-elle la taille de l'image ?**
Non, ici : v3 fait 607 Mo contre 590 Mo pour v2. Les dépendances (scikit-learn, numpy, scipy) sont des roues précompilées : la v2 n'installe aucun compilateur, donc l'étape `builder` n'a rien à laisser derrière elle. La v3 ajoute même le `venv` et sa copie de `pip`/`setuptools` (environ 17 Mo). Le multi-étapes est utile quand la construction demande des outils lourds (`gcc`, en-têtes, Node pour un front-end) qu'on ne veut pas livrer. Il faut mesurer avant de conclure.

**Q4. Pourquoi `--host 0.0.0.0` et `API_URL: http://api:8000` ?**
Dans un conteneur, `127.0.0.1` désigne le conteneur lui-même : un serveur lié à `127.0.0.1` n'accepte pas les connexions qui arrivent par le port publié (panne 2 : conteneur `Up`, `curl` en échec). `0.0.0.0` écoute sur toutes les interfaces. De même, dans le conteneur `ui`, `localhost` désignerait l'interface elle-même : sur le réseau `backend` de Compose, les services se joignent par leur nom (`api`), résolu par le DNS interne de Docker.

**Q5. À quoi servent le `HEALTHCHECK` et `depends_on: condition: service_healthy` ?**
Un conteneur « démarré » n'est pas forcément prêt : l'API peut planter au chargement du modèle. Le `HEALTHCHECK` interroge `/health` toutes les 10 s et donne l'état `healthy` / `unhealthy`. Avec `service_healthy`, `ui` ne démarre qu'une fois l'API saine : au T9, l'API sans modèle redémarre en boucle et `ui` reste `Created`, au lieu d'afficher « API injoignable ». `docker compose up --wait` s'appuie sur le même état.

## Difficultés rencontrées

- Kit `appliquer_tp6.py` (version Docker) absent : `scripts/smoke_test.py`, `tests/test_tp6_conformite.py`, `ui/Dockerfile` et ce rapport ont été écrits d'après la marche à suivre.
- Un build de mesure (v2 après modification des dépendances) est resté bloqué environ une heure dans `pip install`, puis a échoué (réseau). Relancé : 36,1 s.
- Une erreur ponctuelle de BuildKit (`parent snapshot ... does not exist`) : résolue en relançant le build.
- `from sentiment_app import predict` renvoie la fonction `predict` exportée par le paquet, pas le module : `api/model.py` passe par `sys.modules["sentiment_app.predict"]`.


