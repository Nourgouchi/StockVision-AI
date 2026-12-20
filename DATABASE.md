# Base et gouvernance

`DATABASE_URL` sélectionne SQLite ou PostgreSQL via SQLAlchemy. Exemple PostgreSQL local : `postgresql+psycopg://stockvision:mot-de-passe@127.0.0.1:5432/stockvision`. Le schéma est initialisé par l’API ou la commande `python -m stockvision.pipeline setup`.

| Objet | Usage |
| --- | --- |
| sales | Caisse PostgreSQL, source CDC en déploiement |
| sales_events, sales_daily | Ventes uniques et agrégats journaliers séparant historique et simulation |
| inventory, stores, products, holidays | Stocks et référentiels |
| forecasts, metrics, family_metrics | Prévisions et évaluation |
| recommendations, audit | Décisions et journal d’actions |
| users, pipeline_runs | Accès et suivi des traitements |

Le catalogue sélectionné ne contient aucune carte de fidélité. Les identifiants de comptes et d’audit sont des données à accès restreint. Les mots de passe sont dérivés avec scrypt et un sel unique. Les secrets sont fournis via l’environnement et `.env` est exclu de Git. Si une carte de fidélité est introduite, remplacer l’identifiant par un HMAC à clé dédiée avant Bronze. Ne conserver aucune colonne personnelle superflue.

Règles de conservation de la démonstration : données de caisse et logs Kafka 72 h, audit et décisions 90 jours, historique agrégé et modèles jusqu’à la fin du projet universitaire. La rétention Kafka est configurée. Les purges SQL et Delta sont des opérations manuelles à réaliser selon ces délais.

## Calculs de stock

La couverture est la quantité disponible divisée par la demande journalière prévue. Le stock de sécurité vaut `1,65 × écart-type de la demande × √délai`. Le seuil d’alerte additionne la demande du délai et le stock de sécurité. La quantité recommandée cible sept jours de demande supplémentaires après le délai. La série historique sert de référence si les prévisions manquent. Une décision ferme la recommandation et conserve son auteur dans l’audit. Le taux d’acceptation divise les acceptations par les décisions effectuées.

Le taux simulé de ruptures évitées se calcule parmi les couples magasin-produit dont le stock projeté est insuffisant sur le délai fournisseur plus sept jours. Une rupture est comptée comme évitée si le stock couvre la demande pendant le délai et si la quantité acceptée couvre le déficit restant. Le scénario suppose une réception complète au terme du délai et une demande quotidienne constante.

## Tables Delta Gold du périmètre automobile

- gold/inventory joint les stocks SQL et les cumuls historiques et simulés de gold/sales. La quantité tient déjà compte des ventes de caisse. Elle ne doit pas être diminuée une seconde fois.
- gold/sales_cube contient les huit regroupements de jour, magasin et famille. Filtrer aggregation_level avant de sommer. Le niveau 0 est le détail et le niveau 7 est le total général. Les bits 4, 2 et 1 marquent respectivement un jour, un magasin et une famille agrégés.
- gold/decisions contient les décisions traitées. Le champ actor est pseudonymisé par HMAC-SHA256 avec APP_SECRET et le préfixe gold:actor:. Une rotation de ce secret change les pseudonymes au prochain export. Les comptes et le journal d’audit restent dans PostgreSQL avec un accès restreint.

Les instantanés sont recalculés après le batch, après le traitement des ventes en streaming et lors de l’export des décisions. Une vente directe SQL nécessite un rapprochement avant de mettre à jour les agrégats Delta. La dernière date du lot est contrôlée par rapport à la fin de l’historique de démonstration. Pour le flux, le minimum attendu est le lendemain du dernier jour historique. Ce contrôle porte sur le lot et ne mesure pas le délai réseau.

La table account_access complète users avec enabled et revision. Un compte sans entrée est actif avec la révision 0. Les jetons signés comportent la révision du compte. Une modification administrative augmente cette révision dans la même transaction que le journal d’audit.
