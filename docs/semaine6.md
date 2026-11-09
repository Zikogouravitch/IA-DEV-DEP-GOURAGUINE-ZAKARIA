# Semaine 6 : le paquet, notes du binôme

> Trois questions, quelques phrases chacune. Répondez avec ce que vous avez observé.

## 1. Pourquoi le modèle n'est-il pas dans la roue ? Comment le paquet le trouve-t-il ?

>Le modèle est séparé du code pour garder une roue légère et éviter de versionner les données entraînées dans Git. Son chemin est fourni via `SENTIMENT_MODELE`. Le test hors dépôt a confirmé que sans cette variable, le modèle est introuvable, et qu'avec elle, la prédiction retourne `POSITIVE` avec un score de `0.777`.

## 2. Qu'est-ce qui a changé dans api/model.py quand predict() est entré dans le paquet, et pourquoi est-ce mieux ?
>La fonction `predict()` a été déplacée dans `sentiment_app` et est réutilisée par l'API, la CLI et l'interface. `api/model.py` l'appelle désormais au lieu de dépendre de `src/predict.py`. Cela évite la duplication du code et la modification de `sys.path`.

## 3. La roue installée hors du dépôt : qu'a-t-il fallu lui fournir, et pourquoi scikit-learn est-il épinglé dans pyproject.toml ?
>La roue `sentiment_app-0.6.0-py3-none-any.whl` a été installée dans un environnement virtuel indépendant. Il a fallu fournir le chemin du modèle via `SENTIMENT_MODELE`. Scikit-learn est épinglé pour assurer la compatibilité entre la version utilisée lors de l'entraînement et celle utilisée pour charger le modèle.
