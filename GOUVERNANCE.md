# Gouvernance et confidentialité

## Périmètre et responsabilités

Cette installation pédagogique aide à proposer une commande. Le gestionnaire garde la décision finale. Les comptes identifient des personnes même si les ventes de la démonstration sont simulées. Utiliser des comptes fictifs pour la soutenance. Avant un usage réel, documenter le responsable du traitement, son contact, les sous-traitants, les pays d'hébergement et de transfert, le droit applicable et la base légale de chaque finalité. Le responsable doit vérifier les obligations locales et l'applicabilité du RGPD. Ces mesures techniques ne constituent pas une certification.

| Actif et finalité | Responsable opérationnel | Accès prévu | Durée cible et action |
|---|---|---|---|
| Comptes et droits pour authentifier | Administration | Titulaire et administrateur, hachage réservé au service | Désactiver au départ, examiner puis supprimer sous 30 jours |
| Audit des actions pour instruire un incident | Administration | Administrateur, extrait personnel du titulaire | 90 jours puis suppression SQL |
| Décisions pour expliquer le réapprovisionnement | Gestion | Lecture métier, auteur en clair réservé à l'administration et à son propre export | Après 365 jours, dissocier le compte, conserver la décision sans auteur |
| Sélection MFCS, événements et messages bruts pour rejouer | Équipe données | Exploitant du lakehouse uniquement | Revue à 30 jours puis suppression des lots inutiles |
| Silver, agrégats, indicateurs et expériences MLflow | Équipe données et modélisation | Services, indicateurs pour les trois rôles | Revue à la fin du semestre, supprimer les volumes devenus inutiles |
| Sauvegardes | Exploitant | Accès restreint, chiffrement à prévoir sur l'hôte | Rotation proposée sur 30 jours, réappliquer les effacements après restauration |

Les durées sont des choix du projet à valider. Seules les deux règles SQL pour l'audit et les décisions sont exécutables par la commande ci-dessous. Les autres opérations restent manuelles. Protéger les volumes et restreindre les comptes techniques, y compris l'accès direct aux outils BI. Les rôles de l'API ne protègent pas à eux seuls un accès direct à la base.

## Procédure opérateur

1. Dans **Catalogue et confidentialité**, consulter les échéances en tant qu'administrateur. Dans le même environnement que l'API, exécuter `python -m stockvision.governance` pour simuler. Airflow réalise uniquement cette simulation.
2. Vérifier la base cible, les exceptions de conservation et les sauvegardes. Après validation du responsable, exécuter `python -m stockvision.governance --apply`. La transaction efface les traces échues et met à NULL les auteurs des décisions terminées arrivées à échéance. Consigner la date et les compteurs sans noms.
3. Sur la pile complète, régénérer Gold avec `python -m stockvision.pipeline export-decisions`. L'auteur est pseudonymisé par HMAC avec APP_SECRET. Il demeure potentiellement réidentifiable. Examiner aussi les anciennes versions Delta, les sauvegardes et exports. Planifier le nettoyage Delta en respectant les lecteurs et les délais de sécurité. Ne jamais supprimer le répertoire de transactions à la main.

## Accès, correction et incidents

Le titulaire télécharge un extrait de son compte, de ses actions, des modifications d'accès et de ses décisions via **Mes données**. Pour une demande complète, une correction, une opposition, une limitation ou un effacement, contacter l'administrateur de l'installation. Il vérifie l'identité, consigne une référence et la date, transmet au responsable, examine les copies et éventuelles obligations de conservation, puis communique la réponse par un canal privé. Une désactivation révoque l'accès. L'effacement individuel nécessite aussi le traitement des références dans les journaux, décisions, exports et sauvegardes.

En cas d'incident, isoler le service concerné, révoquer les accès exposés, conserver les éléments nécessaires à l'analyse, documenter le périmètre et prévenir le responsable. Évaluer les notifications requises et vérifier la correction avant réouverture. Aucun secret, export personnel, fichier de facturation ou volume local ne doit être publié sur GitHub.

## Catalogue et qualité

`GET /catalog` inspecte les tables et vues SQL autorisées à chaque requête et expose les contrats Delta déclarés dans `stockvision/governance.py`. Un contrat décrit une structure attendue, même si la démo légère n'a créé aucune table Delta. Pour chaque évolution, mettre à jour le contrat, contrôler le schéma réel et rejouer les tests. Documenter l'origine, le responsable métier et la classification de tout nouveau champ. L'interface permet de filtrer les champs et d'exporter le dictionnaire en CSV sans échantillon de données.
