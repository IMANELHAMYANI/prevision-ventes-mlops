# Cadrage — Prévision des ventes par magasin et par rayon (Sujet 21)

*Jalon J1. Chiffres issus de `reports/reference.json` et `reports/rapport_donnees.json` (tag Git `j1`).*

## 1. Problème métier

Une enseigne de distribution (Corporación Favorita, 54 magasins en Équateur) passe ses commandes **chaque lundi** pour la semaine qui commence, rayon par rayon. Aujourd'hui, la quantité commandée suit une règle fixe : **la moyenne des ventes des quatre dernières semaines**.

Cette règle a deux défauts :
- elle **réagit en retard** aux promotions, aux jours fériés et aux saisons ;
- elle **ignore les fermetures** : une semaine avec deux jours fermés tire la moyenne vers le bas pendant un mois.

Une prévision trop basse crée des **ruptures**, donc de la marge perdue. Une prévision trop haute crée des **invendus**, jetés pour les produits périssables, stockés pour les autres.

**Décision à éclairer** : la quantité à commander pour chaque couple (magasin, rayon) la semaine S, avec les données connues jusqu'au dimanche de la semaine S-1.

**Utilisateur** : le responsable des commandes de chaque magasin, qui n'est pas informaticien.

## 2. Données

| Source | Contenu | Rôle | Licence / conditions |
|---|---|---|---|
| Kaggle « Store Sales — Time Series Forecasting » | ventes quotidiennes de 54 magasins × 33 rayons (2013-2017), promotions, magasins, transactions, pétrole, jours fériés | cible et variables principales | règles de la compétition Kaggle, usage pédagogique |
| NASA POWER | température et pluie quotidiennes aux coordonnées des 22 villes | effet météo sur la fréquentation | données publiques, citation de la NASA |
| OpenStreetMap (Overpass) | nombre de supermarchés et de commerces alimentaires à 5 km du centre-ville | niveau de concurrence locale | ODbL, « © les contributeurs d'OpenStreetMap » |
| Bank Al-Maghrib | cours de référence USD/MAD | conversion du gain en dirhams | données publiques |

**Unité de prévision** : un couple (magasin, rayon) sur une semaine du lundi au dimanche.

### Traitement des fermetures et des promotions

**Fermetures.** Chaque jour de chaque magasin reçoit une cause de fermeture :

| Cause | Règle |
|---|---|
| `absent_fichier` | le jour n'existe pas dans les données (25 décembre) |
| `zero_ventes` | aucune vente sur tout le magasin ce jour-là (1er janvier, travaux) |
| `avant_ouverture` | le jour précède la première vente du magasin |

Chaque semaine garde son **nombre de jours ouverts**. Les couples (magasin, rayon) jamais vendus sont exclus, et un rayon n'entre qu'à partir de sa première vente. Les semaines du séisme d'avril 2016 sont marquées.

**Promotions.** Pour chaque couple (magasin, rayon) et chaque semaine, on calcule le nombre moyen d'articles en promotion et la part des jours ouverts avec au moins une promotion. Ces deux valeurs sont connues avant la semaine, puisque l'enseigne planifie ses promotions.

**Volumes observés** (`reports/rapport_donnees.json`) :

| Élément | Valeur |
|---|---|
| Lignes quotidiennes de `train.csv` | 3 000 888 |
| Table hebdomadaire | 349 303 lignes, 240 semaines (07/01/2013 → 07/08/2017) |
| Couples magasin × rayon actifs | 1 729 |
| Couples exclus (jamais vendus) | 53 |
| Jours magasin ouverts | 83 606 |
| Jours fermés : avant ouverture | 6 744 |
| Jours fermés : aucune vente | 601 |
| Jours fermés : absents du fichier | 201 |
| Semaines magasin avec au moins un jour fermé | 468 |
| Lignes avec au moins un jour de promotion | 42,4 % |
| Transactions manquantes | 0,5 % des lignes |

## 3. Découpage temporel

Un découpage aléatoire mélangerait le futur et le passé, et donnerait une évaluation trop optimiste. On découpe donc dans le temps :

| Période | Semaines | Usage |
|---|---|---|
| Entraînement | jusqu'au 29/08/2016 | apprentissage |
| Validation | 05/09/2016 → 27/02/2017 | choix des réglages, comparaison MLflow |
| Test | 06/03/2017 → 07/08/2017 (23 semaines) | évaluation finale, utilisée **une seule fois** |

## 4. Métriques

**Métrique technique : WAPE** = Σ|ventes − prévision| / Σ ventes.

On ne retient pas le **MAPE**, qui explose quand un rayon vend très peu (une erreur de 2 unités sur 1 vente donne 200 %). On ne retient pas non plus le **RMSE**, qui n'a pas d'unité commune entre un rayon à 5 unités et un rayon à 5 000. Le WAPE pondère chaque erreur par le volume, comme le fait l'impact financier, et il se lit simplement : « on se trompe de X % des volumes ».

**Métrique métier : coût des erreurs en MAD** (voir `src/couts.py`) :

| Type d'erreur | Calcul |
|---|---|
| Rupture | quantité manquante × prix × taux de marge |
| Invendu périssable | quantité en trop × prix × (1 − marge) × taux de perte |
| Invendu non périssable | quantité en trop × prix × 2 % de coût de stockage par semaine |

Le résultat est converti en dirhams au cours USD/MAD de Bank Al-Maghrib.

**Métrique de contrôle : biais** = Σ(prévision − ventes) / Σ ventes. Il indique si l'on commande systématiquement trop ou trop peu.

## 5. Référence et critère de succès

**Référence : la règle actuelle** (moyenne des 4 dernières semaines), évaluée sur la période de test :

Période de test : 06/03/2017 → 13/08/2017, 23 semaines, 39 524 prévisions magasin × rayon. Taux de conversion : 9,6971 MAD pour 1 USD, moyenne des cours de référence Bank Al-Maghrib relevés sur la période.

| | WAPE | Biais | Coût sur 23 semaines | dont ruptures | dont invendus | Coût annualisé |
|---|---|---|---|---|---|---|
| Règle actuelle | 8,96 % | +0,57 % | 48,0 M MAD | 31,8 M | 16,2 M | 108,6 M MAD |
| Règle corrigée des fermetures | 8,93 % | +0,69 % | 47,6 M MAD | 31,3 M | 16,4 M | 107,7 M MAD |

Les deux tiers du coût viennent des ruptures. La règle réagit trop lentement aux hausses, en particulier aux promotions. La correction des fermetures ne rapporte qu'environ 0,4 M MAD sur cette période, parce qu'entre mars et août il n'y a presque pas de fermetures. Son effet porte surtout sur les semaines de fin d'année.

**Critère de succès chiffré** : sur la période de test, le modèle retenu doit atteindre les trois conditions suivantes.
1. Un **WAPE au moins 15 % plus bas** que la règle actuelle, soit **≤ 7,62 %**.
2. Un **coût en MAD au moins 15 % plus bas**, soit **≤ 40,8 M MAD** sur 23 semaines. Cela représente un gain d'au moins 16 M MAD par an.
3. Un **biais compris entre −5 % et +5 %**.

Le **gain annuel estimé** sera la différence de coût annualisé entre la règle actuelle et le modèle.

## 6. Hypothèses déclarées

- Favorita ne publie ni prix ni marges. Les valeurs de `data/ref/rayons.csv` (prix moyen, marge, taux de perte des périssables) sont des **ordres de grandeur supposés**. Le gain en MAD dépend directement de ces valeurs, et une analyse de sensibilité sera faite au J4.
- Les ventes sont en unités, ou en kilos pour certains rayons frais. Le coût est un **ordre de grandeur relatif** : la comparaison règle / modèle reste valable même si les prix sont imprécis.
- OpenStreetMap décrit la situation **actuelle** : c'est une variable statique de concurrence, pas une série historique.
- La météo de la semaine S n'est pas connue le lundi matin. Au J2, seule la météo **passée** ou des normales saisonnières seront utilisées, pour éviter toute fuite d'information.
- Les transactions (nombre de tickets) ne sont connues qu'après coup : elles ne seront utilisées qu'en décalage (S-1 et avant).

## 7. Conformité — loi 09-08

Le projet ne traite **aucune donnée à caractère personnel** : les ventes sont agrégées par magasin et par rayon, sans client identifiable. La météo, OpenStreetMap et les cours de change sont des données publiques non nominatives. Aucune déclaration auprès de la CNDP n'est donc nécessaire pour ce traitement. Une évolution vers des données de fidélité client changerait cette conclusion.
