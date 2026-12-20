# Prévision de demande

Deux modèles Random Forest Spark MLlib calculent une prévision quotidienne à J+1…J+7 et J+1…J+14. Les entrées utilisent les niveaux récents, lags, moyennes glissantes, nombre de jours de promotion connus, calendrier et jours fériés nationaux. Une date absente dans l’historique d’un couple est traitée comme zéro unité. La baseline répète les sept derniers jours connus.

Les labels d’entraînement précèdent les dates cibles des deux fenêtres de test par horizon. Chaque fenêtre de test ne dispose que de l’information connue à son origine. Les valeurs futures n’ont aucun label. Le rejeu ne participe pas à l’entraînement.

MAE et RMSE sont exprimées en unités. WAPE est exprimée en pourcentage et vaut `null` quand la demande réelle totale est nulle. Les agrégats sont calculés par horizon et famille. Les expériences MLflow portent la provenance des données. En mode standard, chaque modèle est sauvegardé et rechargé avant la prédiction d’évaluation.

```powershell
.venv/Scripts/python -m stockvision.ml --evaluation-only
.venv/Scripts/python -m mlflow ui --backend-store-uri sqlite:///artifacts/models/mlflow.db
```

Un score issu du générateur de démonstration valide la chaîne de calcul. L’évaluation Favorita requiert les fichiers Kaggle.
