# TP5 : MLflow, MLOps et DVC, rappel

Module « Développement et déploiement d'applications intelligentes » · Fil rouge : `sentiment-app` · Poste de référence : Windows PowerShell

> **Provenance de ce rappel.** Je n'ai pas pu rouvrir le fichier `TP5_complet.md` d'origine. Ce rappel est reconstitué à partir des échanges où le TP5 a été écrit et testé (énoncé, README, diapositives, quiz). Les valeurs chiffrées viennent de ces échanges. Les points marqués **à vérifier** sont ceux où je ne peux pas confirmer le texte exact du TP d'origine.

---

## 1. Objectif du TP5

Passer d'un modèle entraîné « à la main » à un modèle **reproductible, tracé et servi** :

1. **Versionner** les données et le pipeline (DVC, avec Git pour le code).
2. **Tracer** chaque essai d'entraînement : paramètres, métrique, fichiers, modèle (MLflow).
3. **Promouvoir** le meilleur modèle dans un registre, sous l'alias `champion`, seulement s'il dépasse un seuil.
4. **Servir** : le code de prédiction charge `models:/sentiment@champion` sans connaître de numéro de version.

Preuve de réussite : un camarade clone le dépôt, exécute `dvc pull` puis `dvc repro`, et obtient le même F1.

---

## 2. MLOps et rôle de chaque outil

**MLOps** : ensemble de pratiques qui rendent un projet de machine learning reproductible, traçable et déployable, comme le DevOps le fait pour le logiciel. On y versionne, en plus du code, les **données**, les **paramètres**, les **modèles** et les **résultats d'expériences**.

Chaque outil répond à une question différente :

| Outil | Question à laquelle il répond | Ce qu'il garde |
|---|---|---|
| **Git** | Quelle version du code ? | Code Python, `dvc.yaml`, `params.yaml`, fichiers `.dvc`, `dvc.lock` |
| **DVC** | Quelle version des données et du pipeline ? Que faut-il rejouer ? | Empreintes (hash) des gros fichiers, cache, remote, graphe des étapes |
| **MLflow** | Quel essai a donné quel score ? Quel modèle est en service ? | Runs (paramètres, métriques, artefacts), registre de modèles, alias |

Idée centrale : Git garde les petits fichiers de contrôle, DVC garde les gros fichiers, MLflow garde l'historique des essais. Le commit Git fixe le code et le hash des données ; DVC restitue les données réelles ; MLflow relie chaque run à ce contexte.

### Glossaire

| Terme | Définition |
|---|---|
| **Run MLflow** | Une exécution d'entraînement enregistrée, avec ses paramètres, métriques et fichiers |
| **Expérience MLflow** | Regroupement de runs (ici `sentiment-app`) |
| **Registre de modèles** | Catalogue des modèles promus, avec versions et alias (ici le nom `sentiment`) |
| **Alias `champion`** | Étiquette qui désigne la version servie ; pour changer de modèle, on déplace l'alias |
| **Fichier `.dvc`** | Petit fichier suivi par Git, qui contient le hash d'un fichier de données |
| **Cache DVC** | Copie locale des fichiers suivis, rangée par hash (`.dvc\cache`) |
| **Remote DVC** | Stockage distant où DVC envoie et récupère le cache (ici `C:\dvc-remote`) |
| **`dvc.yaml`** | Description du pipeline : étapes, dépendances (`deps`), paramètres (`params`), sorties (`outs`), métriques |
| **`dvc.lock`** | Empreintes figées du dernier `dvc repro` ; à committer pour une reproduction exacte |
| **`params.yaml`** | Paramètres lus par le pipeline (`seed`, `ngram_max`, `min_df`, seuil de promotion) |
| **Expérience DVC** | Variante du pipeline lancée avec `dvc exp run` et d'autres paramètres |
| **F1 macro** | Moyenne des F1 par classe : chaque classe compte autant, quelle que soit sa taille |

---

## 3. Vue d'ensemble du pipeline

```text
data\demo_reviews.csv --(dvc add)--> data\demo_reviews.csv.dvc (empreinte) --> cache DVC --> remote DVC
        |
        v
prepare (src\prepare.py) --> data\prepared\
        |
        v
train (src\train.py) --> models\sentiment.joblib, models\metrics.json, run MLflow
        |                                              |
        v                                              v
dvc exp run (variantes)                     promote (src\promote.py)
                                                       |  registre "sentiment", alias champion
                                                       v
                                  predict (src\predict.py) --> models:/sentiment@champion
```

Jeu de démonstration : **290 avis** (français), classes positif / neutre / négatif, la classe **neutre** étant la plus fréquente. Découpage stratifié : **217 en entraînement, 73 en test**. Modèle : TF-IDF puis régression logistique.

---

## 4. Les étapes du TP

Les étapes 1 à 6 sont celles que j'ai testées avec vous. **Les étapes 7 à 10 sont reconstituées : à vérifier contre `TP5_complet.md`** pour la numérotation exacte.

### Étape 1 : environnement et base MLflow

**Pourquoi.** Un environnement isolé garantit les versions prévues. MLflow doit écrire dans une base connue, sinon il crée un dossier `mlruns\` et les commandes suivantes ne retrouvent pas les runs.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -c "import numpy, pandas, sklearn, mlflow, dvc, pyarrow; print('ok')"
$env:MLFLOW_TRACKING_URI = "sqlite:///mlflow.db"
```

Attendu : `ok`, et `$env:MLFLOW_TRACKING_URI` affiche `sqlite:///mlflow.db`.

- La variable `$env:` n'existe que dans la fenêtre courante : la redéfinir dans chaque nouveau terminal.
- Lancer les commandes depuis la **racine du projet**, sinon un second `mlflow.db` est créé ailleurs.
- Si `Activate.ps1` est refusé : `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### Étape 2 : initialiser Git et DVC

**Pourquoi.** DVC s'appuie sur Git : le dépôt Git doit exister avant `dvc init`.

```powershell
Test-Path .git
Test-Path .dvc
git init -b main
git add .
git commit -m "Projet initial"
dvc init
git add .dvc .dvcignore
git commit -m "Initialisation de DVC"
git ls-files .dvc
```

Attendu pour `git ls-files .dvc` : `.dvc/.gitignore` et `.dvc/config`.

- `git init -b main` seulement si `.git` n'existe pas.
- Si `dvc init` répond `'.dvc' exists` : DVC est déjà initialisé, **ne pas** utiliser `dvc init -f`.
- Si `.dvc/tmp` apparaît dans la liste : `git rm -r --cached .dvc/tmp`, puis committer.

### Étape 3 : générer et suivre les données

**Pourquoi.** Git ne doit pas contenir le CSV, seulement son empreinte.

```powershell
python src\make_demo.py
git ls-files | Select-String "csv"
dvc add data\demo_reviews.csv
git add data\demo_reviews.csv.dvc data\.gitignore
git commit -m "Suivi des donnees avec DVC"
```

Puis le stockage distant :

```powershell
New-Item -ItemType Directory -Force -Path C:\dvc-remote | Out-Null
dvc remote list
dvc remote add -d monstockage C:\dvc-remote
git add .dvc/config
git commit -m "Stockage distant DVC"
dvc push
dvc status -c
```

Attendu : `Cache and remote 'monstockage' are in sync.`

- **Piège** : `dvc add` échoue si le CSV est déjà suivi par Git. Le retirer d'abord : `git rm --cached data\demo_reviews.csv`, committer, puis `dvc add`.
- Les avertissements `missing version info` pour `data\prepared` et `models\sentiment.joblib` sont normaux avant l'étape 4.
- `dvc push` écrit `Everything is up to date` si tout est déjà envoyé : vérifier que `C:\dvc-remote` contient des fichiers.

### Étape 4 : nettoyer, découper, entraîner (`dvc repro`)

`dvc.yaml` décrit deux étapes :

- `prepare` : dépend de `src/prepare.py` et du CSV ; paramètres `prepare.seed` et `prepare.test_size` ; produit `data/prepared/`. Supprime les avis vides et les doublons, découpe de façon stratifiée.
- `train` : dépend de `src/train.py` et de `data/prepared/` ; paramètres `train.seed`, `train.ngram_max`, `train.min_df` ; produit `models/sentiment.joblib` et la métrique `models/metrics.json`. Journalise un run MLflow (paramètres, métrique, `metrics.json`, modèle).

```powershell
dvc repro
dvc dag
dvc metrics show
dvc repro
```

Attendu :

```text
train : 217 avis, test : 73 avis -> data\prepared
F1 macro (test) : 0.8368 | run MLflow : <identifiant>
```

Le second `dvc repro` affiche `Data and pipelines are up to date.` : DVC ne recalcule rien si aucune dépendance n'a changé. Il faut committer `dvc.lock` avec `dvc.yaml`.

### Étape 5 : comparer trois essais (`dvc exp`)

**Pourquoi.** Une expérience contrôlée ne change qu'un paramètre à la fois.

```powershell
dvc exp run --set-param train.ngram_max=1
dvc exp run --set-param train.ngram_max=3
dvc exp show --only-changed
dvc params diff
git checkout params.yaml
dvc repro
```

Résultats mesurés (mêmes données, même graine) :

| `ngram_max` | F1 macro |
|---|---|
| 1 | **0,8445** |
| 2 (référence) | 0,8368 |
| 3 | 0,7693 |

Sur ce petit jeu de 290 avis, un vocabulaire plus long dégrade le score : le vocabulaire devient trop épars. Sur des données réelles plus volumineuses, les n-grammes plus longs restent utiles.

- **Attention** : `dvc exp run` applique le résultat à l'espace de travail (`params.yaml` et `models\` reflètent la dernière expérience). Restaurer la référence avec `git checkout params.yaml`, puis `dvc repro`.
- Si `dvc exp show` affiche un `!` : vérifier la règle `models/*` et `!models/metrics.json` dans `.gitignore`.

### Étape 6 : promouvoir le meilleur run

**Pourquoi.** Le code client charge `models:/sentiment@champion`. Pour changer de modèle, on déplace l'alias.

```powershell
$env:MLFLOW_TRACKING_URI = "sqlite:///mlflow.db"
python src\promote.py
echo "code de retour : $LASTEXITCODE"
```

`promote.py` cherche dans l'expérience `sentiment-app` le run terminé au meilleur `f1_macro` (tous les runs, pas seulement la référence), le compare au seuil `promote.min_f1` de `params.yaml` (proposition : **0,80**), puis l'enregistre dans le registre `sentiment` avec l'alias `champion`.

Attendu (le meilleur run est `ngram_max=1`) :

```text
Promu : version 1 (F1 0.8445, run <identifiant>)
```

code de retour `0`. Avec un seuil trop élevé (`min_f1: 0.85`) :

```text
Refusé : F1 0.8445 < seuil 0.85 (run <identifiant>)
```

code de retour `1`. Restaurer ensuite le seuil.

MLflow 3 affiche un avertissement `Run with id ... has no artifacts at artifact path 'model', registering model based on models:/m-... instead` : il est attendu, l'enregistrement réussit.

### Étape 7 : prédire (à vérifier)

```powershell
python src\predict.py "Le film est excellent, je recommande." "Le service est décevant."
python src\predict.py --registre "Le film est excellent, je recommande."
```

Attendu :

```text
positif	Le film est excellent, je recommande.
neutre	Le service est décevant.
```

La seconde prédiction est une limite à expliquer : classe majoritaire « neutre » et petit jeu de données. La probabilité du négatif reste supérieure à celle du positif. L'option `--registre` charge `models:/sentiment@champion` (ici `ngram_max=1`), alors que `models\sentiment.joblib` correspond à la dernière exécution (`ngram_max=2`) : les deux modèles peuvent différer sur d'autres phrases.

### Étape 8 : effet d'un paramètre sur le pipeline (à vérifier)

Modifier `min_df` de `2` à `3` dans `params.yaml`, puis `dvc repro` : seule l'étape `train` est rejouée, `prepare` ne l'est pas car ses dépendances et paramètres n'ont pas changé. F1 mesuré dans les diapositives : 0,8312 pour `min_df = 3`. Restaurer ensuite `params.yaml`.

### Étape 9 : tests automatisés

```powershell
pytest -q
```

Attendu : `27 passed` d'après l'énoncé et le README (**à vérifier** : les diapositives mentionnent 30 tests, ce qui correspond peut-être à une version plus récente de `TP5_complet.md`).

| Fichier | Ce qu'il vérifie |
|---|---|
| `test_make_demo.py` | 290 avis, labels autorisés, avis uniques, reproductibilité |
| `test_prepare.py` | nettoyage, doublons, découpage stratifié sans recouvrement |
| `test_train.py` | F1 dans [0, 1], effet de `ngram_max` sur le vocabulaire, fichiers de sortie |
| `test_mlflow_tracking.py` | run terminé, paramètres, métrique, `metrics.json`, modèle rechargeable |
| `test_promote.py` | promotion acceptée (alias posé), refus sous le seuil |
| `test_predict.py` | une étiquette par avis, orientation des probabilités |
| `test_pipeline_files.py` | cohérence entre `dvc.yaml`, `params.yaml` et les scripts |

Les tests utilisent une base SQLite temporaire : ils ne modifient ni `mlflow.db` ni le registre du projet.

### Étape 10 : interface MLflow et livrable (à vérifier)

```powershell
$env:MLFLOW_TRACKING_URI = "sqlite:///mlflow.db"
mlflow ui --backend-store-uri $env:MLFLOW_TRACKING_URI
```

Ouvrir `http://127.0.0.1:5000` (arrêt avec `Ctrl+C`). À faire dans l'interface :

1. Ouvrir l'expérience `sentiment-app` et trier par `f1_macro` : le run `tfidf-logreg-ngram1` doit être en tête (0,8445).
2. Cocher les trois runs (`ngram1`, `ngram2`, `ngram3`) et cliquer sur **Compare** : vérifier que seul `ngram_max` varie (`min_df` et `seed` identiques).
3. Ouvrir un run : paramètres, métriques, artefacts, lien vers le modèle enregistré.
4. Onglet des modèles : une version du modèle `sentiment`, alias `champion`, run source.

Les libellés exacts des onglets peuvent varier selon la version de l'interface.

**À rendre** : dépôt Git avec un commit par étape ; `dvc.yaml`, `dvc.lock`, `params.yaml`, `data/demo_reviews.csv.dvc` ; captures de `mlflow ui` (comparaison des essais, registre) ; réponses aux questions. Barème : **proposition à ajuster** (non fixé).

---

## 5. Questions de réflexion

1. Pourquoi un vocabulaire plus long (`ngram_max = 3`) ne gagne-t-il pas toujours ? Pourquoi `n = 1` est-il le meilleur ici ?
2. Quelle différence entre `deps`, `params`, `outs` et `metrics` ? Que se passe-t-il si vous modifiez `src/train.py` sans toucher aux données ?
3. Après avoir modifié `min_df`, quelles étapes `dvc repro` rejoue-t-il ? Justifiez à partir de `dvc.yaml`.
4. Pourquoi `dvc exp show` affiche-t-il une ligne pour l'expérience et une pour l'espace de travail ?
5. Pourquoi committer `dvc.lock` avec `dvc.yaml` ? Que se passe-t-il si un collègue ne récupère que `dvc.yaml` ?
6. Pourquoi charger `models:/sentiment@champion` plutôt qu'un numéro de version ou un fichier local ?
7. Quel est le rôle du seuil `promote.min_f1` ? Comment l'utiliser pour faire échouer une chaîne d'intégration continue ?

---

## 6. Dépannage rapide

| Symptôme | Cause probable | Action |
|---|---|---|
| `Activate.ps1` refusé | Stratégie d'exécution | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `.venv` introuvable | Archive sans environnement | `py -3.13 -m venv .venv`, puis `pip install -r requirements.txt` |
| Liste d'essais vide dans `mlflow ui` | `MLFLOW_TRACKING_URI` non défini dans ce terminal, ou mauvais dossier | Redéfinir la variable, lancer depuis la racine du projet |
| `dvc add` échoue | CSV déjà suivi par Git | `git rm --cached`, committer, puis `dvc add` |
| `'.dvc' exists` | DVC déjà initialisé | Ne pas utiliser `dvc init -f` |
| `!` dans `dvc exp show` | Règle `.gitignore` manquante pour `models/` | `models/*` et `!models/metrics.json` |
| `params.yaml` modifié après `dvc exp run` | Résultat appliqué à l'espace de travail | `git checkout params.yaml`, puis `dvc repro` |
| `dvc push` sans transfert | Rien de nouveau, ou remote vide | `dvc remote list`, contenu de `C:\dvc-remote`, `dvc push -v` |
| Erreurs `numpy` (cp311), `pyarrow`, `antlr4`, `pathspec` | Versions de Python ou de paquets incompatibles | Recréer le venv avec Python 3.13 et réinstaller `requirements.txt` |

---

## 7. Limites et points à valider

- Le seuil de promotion **0,80** est une proposition, pas une valeur établie.
- Le **barème** du TP5 est une proposition à ajuster.
- Le jeu de démonstration est petit (290 avis) et la classe neutre est majoritaire : les écarts de F1 entre essais sont indicatifs.
- Les commandes ont été vérifiées dans un environnement Linux isolé pour les sorties (entraînement, expériences, promotion, refus, prédictions). Les commandes PowerShell n'ont pas toutes été exécutées sous Windows par moi.
- L'étape 3 à l'étape 10 est reconstituée à partir d'échanges : comparer avec `TP5_complet.md` avant diffusion.
