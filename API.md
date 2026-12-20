# API REST

Swagger est exposé à `/docs` et le schéma à `/openapi.json`.

| Route | Accès |
| --- | --- |
| GET /health | Public |
| POST /auth/login | Identifiant et mot de passe JSON |
| GET /dashboard, /stores, /products, /sales, /stocks, /forecasts, /metrics, /recommendations, /monitoring | Tous les utilisateurs authentifiés |
| POST /recommendations/refresh | Administrateur, gestionnaire |
| POST /recommendations/{id}/decision | Administrateur, gestionnaire |
| GET et POST /users, GET /audit | Administrateur |

Présenter le jeton retourné par la connexion sous la forme `Authorization: Bearer <token>`. Il expire après une heure. Une décision prend `{"status":"accepted"}` ou `{"status":"rejected"}`. Les prévisions prennent `store`, `item` et `horizon` (7 ou 14). Conflits et accès non autorisés renvoient les statuts HTTP appropriés.

## Détail des erreurs par période

GET /metrics fournit également periods. Chaque ligne correspond à un horizon, une origine de prévision, une famille et un modèle. Les champs start et end bornent la période observée incluse. MAE et RMSE sont en unités, WAPE en pourcentage. Seules les lignes de test ayant une observation et une référence sont utilisées.

## Administration

GET /users retourne username, role et enabled. POST /users crée un compte actif. PATCH /users/{username} accepte un ou plusieurs champs parmi role, enabled et password. Ces routes et GET /audit nécessitent le rôle administrateur. La modification de son propre compte est bloquée avec le code 409. Les mots de passe nécessitent entre 12 et 128 caractères. Le journal ne contient pas les mots de passe.


## Métadonnées et droits

| GET authentifié | Périmètre |
|---|---|
| /catalog | Dictionnaire filtré selon le rôle, sans hachage des mots de passe |
| /privacy/me | Extrait JSON limité au titulaire du jeton |
| /privacy/retention | Compteurs sans suppression, administrateur uniquement |
