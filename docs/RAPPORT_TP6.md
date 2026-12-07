# TP6 : conteneurisation de l'API et déploiement avec Docker Compose, rapport

Poste : Windows 11, PowerShell, Docker Desktop (moteur Linux 29.1.3, Compose v2.40.3).

## Objectifs de l'énoncé et preuves

| # | Objectif | Preuve mesurée |
|---|---|---|
| O1 | Le Dockerfile construit l'image de l'API et la démarre | `GET /health` : 200, `{"status":"OK","model":"tfidf-logreg (TP2, models/sentiment.joblib)"}` |
| O2 | Couches ordonnées pour le cache | Après ajout d'un commentaire dans `api/main.py` : rebuild en **2,0 s**, `[builder 5/5] RUN pip install -r requirements-api.txt` marqué `CACHED` |
| O3 | Image sûre et propre | `uid=10001(appuser)` ; `.env` et `.venv` absents de `/app` ; état `healthy` |
| O4 | Configuration externalisée | `API_PORT=8010` : `/health` répond sur 8010 et plus sur 8000, identifiant d'image inchangé (`7b6d44847257`) ; `UVICORN_LOG_LEVEL=warning` : conteneur recréé sans build (T10) ; `MODEL_PATH` changé dans Compose (T9) |
| O5 | Plusieurs services avec Compose | `docker compose up --wait` : `api` puis `ui` passent `healthy` ; avec une API en panne, `ui` reste `Created` (T9) |
| O6 | Validation automatique | `python scripts/smoke_test.py` : **9/9** ; `pytest -q` : 163 passed (voir T12) |

## Adaptations au dépôt

| Écart avec la marche à suivre | Raison |
|---|---|
| Modèle `models/sentiment.joblib` (pas `model.joblib`), `MODEL_PATH=/models/sentiment.joblib` | Nom du modèle produit par le pipeline DVC du TP5 |
| `COPY sentiment_app ./sentiment_app` en plus de `COPY api ./api` | L'API importe `sentiment_app.predict` (paquet du TP6 packaging) |
| `requirements-api.txt` et `requirements-ui.txt` au lieu de `requirements.txt` | `requirements.txt` contient MLflow, DVC, Streamlit et `sentence-transformers` (donc `torch`) : plus de 2 Go inutiles dans l'image de l'API |
| `env_file: .env` aussi pour `ui` | L'interface appelle `/v1` avec la clé `API_KEY` lue dans `.env` |
| `.dockerignore` complété (`installateur/`, `mlruns/`, `mlflow.db`, `java/`, `web/`…) | Dossiers lourds propres à ce dépôt |
| `MODEL_PATH` lu par `sentiment_app.predict.chemin_modele()` et journalisé par `api/model.py` | Le chargement du modèle se fait dans le paquet, pas dans `api/model.py` |
| `/health` renvoie `{"status":"OK","model":...}` et non `{"status":"ok","model_loaded":true}` | Contrat de l'API des TP précédents, conservé |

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
| v3 (deux étapes), image finale `sentiment-api:tp6` | 607 Mo | n.m. | n.m. | **2,0 s** | n.m. |

n.m. : non mesuré. Les 8,9 s de la v2 ont été relevés pendant une série de builds qui se suivaient ; les 2,0 s de l'image finale l'ont été séparément, avec `--progress=plain` pour lire les lignes `CACHED`.

Composition de l'image finale (`docker history`, `du`) :

| Élément | Taille |
|---|---|
| Image de base `python:3.12-slim` | 179 Mo |
| Couche `COPY --from=builder /opt/venv /opt/venv` | 331 Mo |
| dont `scipy` + `scipy.libs` | 139 Mo |
| dont `sklearn` | 56 Mo |
| dont `numpy` + `numpy.libs` | 66 Mo |
| Code : `COPY api` + `COPY sentiment_app` | 164 ko |
| Modèle `models/sentiment.joblib` (monté, hors image) | 31 ko |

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

Pile saine : depuis le conteneur `ui`, l'appel à `http://api:8000` renvoie `POSITIVE 0.6684`.

### T10 : configuration sans rebuild

- `UVICORN_LOG_LEVEL=warning` dans `.env` : `Container sentiment-app-api-1 Recreate` ; 0 ligne `GET /health` dans les journaux ; `env` : `MODEL_PATH=/models/sentiment.joblib`, `UVICORN_LOG_LEVEL=warning`. Après restauration de `.env`, les journaux d'accès reviennent.
- `API_PORT=8010` : `/health` répond 200 sur le port 8010, plus rien sur 8000 ; l'image n'est pas reconstruite (même identifiant avant et après).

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

`pytest -q` : **163 passed**, 1 skipped, 1 xfailed. L'énoncé annonce 25 passed (5 tests de l'API + 20 de conformité) ; ce dépôt contient aussi les tests des TP1 à TP5. Pour le périmètre du TP6, `pytest -q tests/test_api.py tests/test_tp6_conformite.py` : **28 passed** (6 + 22). `ruff check .` : aucune remarque.

## Réponses aux questions de compréhension

**Q1. Cache.**
Chaque instruction du Dockerfile produit une couche, mise en cache avec une clé : l'instruction, la couche précédente et, pour un `COPY`, l'empreinte des fichiers copiés. Dès qu'une clé change, cette couche et **toutes les suivantes** sont reconstruites. En v1, `COPY . .` copie tout le dépôt, donc `api/main.py` : un commentaire change l'empreinte, et le `RUN pip install` placé après est rejoué (65,8 s, contre 4,7 s sans changement). En v2, `COPY requirements-api.txt .` et `RUN pip install` passent **avant** `COPY api ./api` : leur clé ne dépend pas du code, elles restent `CACHED` et seule la copie du code est refaite (8,9 s en v2 ; 2,0 s sur l'image finale, avec `#6 CACHED` sur `pip install`). Si on modifie le fichier des dépendances en v2, c'est l'empreinte de ce `COPY` qui change : `pip install` est relancé, ainsi que tout ce qui suit (36,1 s), même pour une simple ligne de commentaire, car le cache compare le contenu du fichier, pas la liste des paquets.

**Q2. Réseau.**
(a) Un conteneur a ses propres interfaces réseau. `127.0.0.1` y désigne sa boucle locale, alors que les requêtes venant du port publié (`-p 8000:8000`) arrivent par son interface réseau externe. Un serveur lié à `127.0.0.1` ne les reçoit donc pas : à la panne 2, le conteneur est `Up` mais `curl` échoue (code 52). `0.0.0.0` écoute sur toutes les interfaces. Sur mon poste, le client et le serveur sont sur la même machine et partagent la même boucle locale : `127.0.0.1` suffit, et évite d'exposer l'API au réseau. (b) Dans le conteneur `ui`, `localhost` désigne le conteneur `ui` lui-même, où rien n'écoute sur 8000. Compose place les deux services sur le réseau `backend` et son DNS interne résout le nom du service : `http://api:8000` atteint le conteneur de l'API sur son port **interne** (constaté : `POSITIVE 0.6684` depuis `ui`). Ce port reste 8000 même quand le port publié sur l'hôte change (`API_PORT=8010`).

**Q3. Multi-étapes.**
Non : la v3 fait **607 Mo**, la v2 **590 Mo**, soit 17 Mo de plus. L'essentiel de l'image, ce sont l'image de base (179 Mo) et les dépendances Python (couche de 331 Mo : `scipy` 139 Mo, `numpy` 66 Mo, `sklearn` 56 Mo) ; le code pèse 164 ko. Ces paquets sont installés depuis des roues précompilées : la v2 n'installe aucun outil de construction, donc l'étape `builder` n'a rien à laisser derrière elle, et la v3 ajoute l'environnement virtuel avec sa copie de `pip`. Une construction en deux étapes réduit fortement la taille quand la construction demande des outils lourds absents de l'exécution : un compilateur et des en-têtes (`gcc`, `build-essential`) pour un paquet sans roue, ou Node.js pour compiler un front-end. On ne copie alors que le résultat.

**Q4. Modèle.**
Avantages du volume : (1) on change de modèle sans reconstruire ni redistribuer l'image : on remplace un fichier de 31 ko et on redémarre le conteneur, au lieu de republier 607 Mo ; la même image sert n'importe quelle version suivie par DVC ; (2) le modèle reste hors de l'image : il n'est pas diffusé avec elle, et il est monté en lecture seule (`:ro`), donc l'API ne peut pas l'altérer. Inconvénients : (1) l'image ne se suffit pas : sans volume elle plante (`FileNotFoundError: modèle introuvable : /models/sentiment.joblib`, panne 1), et si `./models` n'existe pas Docker le crée vide sans erreur ; (2) rien ne lie une version d'image à une version de modèle : on peut monter un modèle entraîné avec une autre version de scikit-learn que celle de l'image, et on ne sait plus quel couple tourne en production. Je l'embarquerais dans l'image pour un déploiement sur un orchestrateur ou un service cloud sans dossier partagé avec l'hôte, où l'on veut une image immuable et versionnée : un seul artefact à déployer et à remettre en arrière. C'est l'extension ci-dessous.

**Q5. Hygiène et secrets.**
Risques observés en T3 : (1) **fuite de secrets** : `COPY . .` a mis dans l'image `/app/.env` (14 lignes, dont les clés d'API), `.git` (tout l'historique) et `mlflow.db` ; quiconque obtient l'image les lit avec `docker run --rm --entrypoint sh sentiment-api:v1 -c "ls -a /app"`, et supprimer le fichier dans une couche suivante ne l'efface pas des couches précédentes ; (2) **contexte énorme** : 2,65 Go envoyés au moteur en 212 s à chaque build, avec `.venv` et `installateur/` ; de plus, la moindre modification d'un fichier du dépôt invalide `COPY . .` et relance l'installation. Pour une clé secrète, je la fournirais **à l'exécution** : par `env_file: .env` (fichier ignoré par Git et par `.dockerignore`, comme `API_KEYS` ici), ou mieux par un secret Compose monté en fichier dans `/run/secrets/`, ou le gestionnaire de secrets de la plateforme. Jamais par `ENV` ni `ARG` dans le Dockerfile : la valeur resterait lisible dans `docker history`.

## Extension : image autonome

`Dockerfile.autonome` part de `sentiment-api:tp6` et y ajoute le modèle.

**Première tentative** (`COPY models/sentiment.joblib ...` avec le contexte `.`) :

```text
ERROR: failed to build: failed to solve: failed to compute cache key: failed to calculate checksum of ref ...: "/models/sentiment.joblib": not found
```

Le fichier existe sur le disque, mais `.dockerignore` contient `models/` : le dossier n'est pas envoyé au moteur, donc `COPY` ne le voit pas.

**Correction, sans retirer `models/` du `.dockerignore`** : le modèle arrive par un second contexte de build, nommé `modele`, auquel le `.dockerignore` de la racine ne s'applique pas.

```dockerfile
FROM sentiment-api:tp6
COPY --from=modele --chown=appuser:appuser sentiment.joblib /models/sentiment.joblib
```

```powershell
docker build -f Dockerfile.autonome --build-context modele=models -t sentiment-api:autonome .
docker run -d --name api-autonome -p 8002:8000 sentiment-api:autonome
```

Preuve, **sans** `-v` :

```text
healthy
{"status":"OK","model":"tfidf-logreg (TP2, models/sentiment.joblib)"}
{"label":"POSITIVE","score":0.6571,"text":"Excellent produit je recommande vivement"}
-rwxr-xr-x 1 appuser appuser 31329 Nov 30 20:05 /models/sentiment.joblib
volumes montés : 0
INFO:     Modèle chargé depuis /models/sentiment.joblib
```

Le modèle appartient à `appuser` (`--chown`). L'image fait 607 Mo, comme `sentiment-api:tp6` : le modèle n'ajoute que 31 ko.

## Difficultés rencontrées

| Message ou symptôme | Cause | Correction |
|---|---|---|
| Kit `appliquer_tp6.py` (version Docker) absent du lot | Fourni séparément par l'enseignant, non reçu | `scripts/smoke_test.py`, `tests/test_tp6_conformite.py`, `ui/Dockerfile` et ce rapport écrits d'après la marche à suivre |
| `AttributeError: 'function' object has no attribute 'MODELE'` (`api/model.py`) | `from sentiment_app import predict` renvoie la fonction `predict` exportée par le paquet, pas le module | Passage par `sys.modules["sentiment_app.predict"]` |
| Build de mesure bloqué environ une heure dans `pip install`, puis `did not complete successfully: exit code: 1` | Coupure réseau pendant le téléchargement des paquets | Build relancé : 36,1 s |
| `ERROR: failed to prepare extraction snapshot ...: parent snapshot ... does not exist: not found` | Erreur ponctuelle de BuildKit après un `docker image prune` | Build relancé |
| `"/models/sentiment.joblib": not found` (extension) | `models/` exclu du contexte par `.dockerignore` | Second contexte : `--build-context modele=models` |
| `ls: cannot access 'C:/Program Files/Git/models/sentiment.joblib'` avec `docker exec ... ls /models/...` | Git Bash convertit les chemins commençant par `/` en chemins Windows | `MSYS_NO_PATHCONV=1`, ou PowerShell |
| `{"detail":"There was an error parsing the body"}` sur `/predict` avec `curl` | Texte accentué mal encodé par la console | `Invoke-RestMethod` avec `charset=utf-8`, ou texte sans accent |
