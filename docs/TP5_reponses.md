# TP5 : MLflow, MLOps et DVC, compte rendu

Projet `sentiment-app`, classification binaire (`positive` / `negative`), TF-IDF puis régression logistique.

## Données et pipeline

- `data/demo_reviews.csv` : 290 avis générés par `src/make_demo.py`, suivis par DVC (`data/demo_reviews.csv.dvc`), envoyés au remote local `C:\dvc-remote` (`monstockage`).
- Étape `prepare` : après suppression des vides et des doublons, il reste **192 avis** (le jeu de démonstration répète beaucoup de phrases), découpés de façon stratifiée en **144 / 48** (`test_size: 0.25`, `seed: 42`).
- Étape `train` : `python src/train.py --pipeline` lit `params.yaml`, entraîne, écrit `models/sentiment.joblib` et `models/metrics.json`, et journalise un run MLflow dans l'expérience `sentiment-app` (base `sqlite:///mlflow.db`).

```text
data\demo_reviews.csv.dvc -> prepare -> train
```

## Résultats mesurés

### Étape 5 : trois essais, un seul paramètre change (`train.ngram_max`)

| Essai | `ngram_max` | `min_df` | F1 macro |
|---|---|---|---|
| `pesky-dole` | 1 | 1 | 0,7496 |
| `hulky-snip` | 2 | 1 | 0,7913 |
| référence (`main`) | **3** | 1 | **0,8748** |

### Étape 6 : promotion

```text
Promu : version 1 (F1 0.8748, run 07f8063527fc42b1aeb99f7ee0462258)   code de retour 0
Refusé : F1 0.8748 < seuil 0.9 (run 07f8063527fc42b1aeb99f7ee0462258) seuil volontairement trop haut
```

### Étape 7 : prédiction par le registre (`models:/sentiment@champion`)

```text
positive	Livraison rapide, produit conforme, très satisfait
negative	Produit cassé et service injoignable, à fuir
```

### Étape 8 : `min_df` de 1 à 2

`prepare` : `didn't change, skipping` ; seul `train` est rejoué : F1 **0,8333**. `params.yaml` restauré ensuite, puis `dvc repro` : `Stage 'train' is cached - skipping run` (le modèle est repris du cache DVC, sans réentraîner).

### Étape 9 : tests

`pytest -q` : **140 passed, 1 skipped, 1 xfailed**, dont 11 tests du TP5 (`tests/test_tp5_pipeline.py`) sur une base MLflow temporaire.

Effet de bord positif : le modèle à trigrammes classe correctement deux avis ironiques du jeu d'or (« Super, encore un colis arrivé en retard… », « Bravo pour l'emballage, le vase est arrivé en morceaux »), auparavant déclarés en erreur connue. Le test `xfail(strict=True)` l'a signalé ; les deux mentions ont été retirées de `data/jeu_or.csv`.

### Étape 10 : interface MLflow

| Capture | Ce qu'elle montre |
|---|---|
| ![ngram1](capture/tfidf-logreg-ngram1.png) | Run `ngram_max = 1` |
| ![ngram2](capture/tfidf-logreg-ngram2.png) | Run `ngram_max = 2` |
| ![ngram3](capture/tfidf-logreg-ngram3.png) | Run `ngram_max = 3`, ici celui de l'étape 8 (`min_df = 2`, F1 0,8333) ; le champion est le run `07f80635…` (`min_df = 1`, F1 0,8748) |
| ![comparaison](capture/metrique.png) | Comparaison des cinq runs (`accuracy`, `f1_macro`) : le run `tfidf-logreg-ngram3` à `min_df = 1` est en tête (0,87), devant `ngram3` à `min_df = 2` (0,83), les deux `ngram2` (0,79) et `ngram1` (0,75) |
| ![registre](capture/sentiment%20v1.png) | Registre : modèle `sentiment`, version 1, alias `@champion`, run source `tfidf-logreg-ngram3` |

## Réponses aux questions

**1. Pourquoi un vocabulaire plus long ne gagne-t-il pas toujours ? Quel `n` est le meilleur ici ?**
Chaque n-gramme ajouté est une nouvelle colonne : le vocabulaire passe de quelques centaines à 797 termes pour 144 avis d'entraînement. Sur peu de données, beaucoup de n-grammes n'apparaissent qu'une fois : ils sont épars et peuvent faire sur-apprendre. Ici pourtant, c'est **`n = 3` qui gagne** (0,8748 contre 0,7496 pour `n = 1`). Le jeu contient 100 avis « mitigés » dont le sentiment est celui de la fin de phrase (« …, mais finalement … ») : seuls des trigrammes comme « mais finalement se » capturent ce retournement, alors qu'un sac de mots simple voit autant de mots positifs que négatifs. Le meilleur `n` dépend donc des données : il se mesure, il ne se devine pas.

**2. Différence entre `deps`, `params`, `outs` et `metrics` ? Et si on modifie `src/train.py` seul ?**
`deps` : fichiers dont dépend l'étape (code, données) ; DVC compare leur hash. `params` : clés précises de `params.yaml` ; seule la modification de ces clés rejoue l'étape. `outs` : fichiers produits, mis en cache DVC et ignorés par Git. `metrics` : fichiers de résultats lisibles par `dvc metrics show` / `dvc exp show` (ici `cache: false` : `metrics.json` reste versionné dans Git). Si on modifie `src/train.py`, qui est un `dep` de `train` seulement, `dvc repro` rejoue `train` et saute `prepare`.

**3. Après avoir modifié `min_df`, quelles étapes `dvc repro` rejoue-t-il ?**
Seulement `train` : `train.min_df` figure dans les `params` de `train`, pas dans ceux de `prepare` (`prepare.seed`, `prepare.test_size`). Constaté : `Stage 'prepare' didn't change, skipping`, puis `Running stage 'train'`.

**4. Pourquoi `dvc exp show` affiche-t-il une ligne pour l'expérience et une pour l'espace de travail ?**
`dvc exp run` enregistre chaque expérience sous une référence Git cachée (`pesky-dole`, `hulky-snip`) rattachée au commit de base (`main`), **et** applique son résultat à l'espace de travail. La ligne `workspace` montre l'état actuel des fichiers (ici `ngram_max = 2`, celui de la dernière expérience), la ligne `main` le commit de référence, et les lignes en dessous chaque expérience sauvegardée. D'où la nécessité de `git checkout params.yaml` puis `dvc repro` pour revenir à la référence.

**5. Pourquoi committer `dvc.lock` avec `dvc.yaml` ?**
`dvc.yaml` décrit les étapes ; `dvc.lock` fige les hash exacts des dépendances, paramètres et sorties du dernier `dvc repro`. Avec `dvc.lock`, un collègue fait `dvc pull` et récupère exactement ces sorties, et `dvc repro` répond `up to date`. Avec `dvc.yaml` seul, DVC ne sait pas quelle version des sorties correspond au code : `dvc pull` ne trouve rien à récupérer pour le pipeline et `dvc repro` relance tout, sans garantie d'obtenir le même F1.

**6. Pourquoi charger `models:/sentiment@champion` plutôt qu'un numéro de version ou un fichier local ?**
Le code de service ne change pas quand le modèle change : pour mettre en service un meilleur modèle, ou revenir en arrière, on déplace l'alias dans le registre. Un numéro de version obligerait à modifier et redéployer le code ; un fichier local ne dit pas de quel run il vient. Constaté au TP : `models/sentiment.joblib` reflète la dernière exécution du pipeline (y compris une expérience), alors que l'alias désigne toujours le modèle validé.

**7. Rôle du seuil `promote.min_f1` ? Comment faire échouer une CI ?**
C'est une porte qualité : aucun modèle n'est promu sous 0,80 de F1 macro, quel que soit le nombre d'essais. `promote.py` renvoie le code 1 en cas de refus ; une étape de CI `python src/promote.py` échoue donc et arrête la chaîne avant le déploiement (constaté : `Refusé : F1 0.8748 < seuil 0.9`, code 1).

## Difficultés rencontrées

- `dvc add` / `dvc push` : la règle `data/*` du `.gitignore` faisait considérer tout `data/` comme ignoré par DVC, qui ne voyait plus `data/demo_reviews.csv.dvc` : `dvc push` répondait `Everything is up to date` sans rien envoyer. Remplacée par `/data/demo_reviews.csv` et `/data/prepared/`.
- Versions : `pathspec` récent incompatible avec DVC 3.55 (`_DIR_MARK`) ; `SQLAlchemy` 2.1 incompatible avec MLflow 2.17 (`FallbackAsyncAdaptedQueuePool`). Corrigé avec `pathspec<0.12` et `sqlalchemy<2.1`.
- Console Windows : `dvc exp show` échoue sur l'encodage (`charmap`) ; contourné avec `$env:PYTHONUTF8 = "1"`.
