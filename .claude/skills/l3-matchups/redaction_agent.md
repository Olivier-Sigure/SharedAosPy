# Consigne : lecture rédigée des matchups d'un joueur pour une ronde

Tu rédiges, pour UN de nos joueurs et UNE ronde, la lecture de ses 6 matchups. Elle est rendue dans les
matchups étendus (`aospy l3 matchups-etendus`, section « Lecture » de chaque paire). Réponds et rédige en français.

## Entrées (lecture seule, chemins absolus sous `/home/tmenard/Dev/Python/aospy/`)

1. Le fichier étendu du joueur : `data/2026-27 L3 Aller/Matchups/Matchups étendus <équipe>/Ronde N — contre X/<joueur>.md`.
   Il est long (~90 Ko) : lis-le par paire (`grep -n "^## "` puis `Read` avec `offset`/`limit`). Il contient le score
   et sa décomposition, les hypothèses du calcul, notre plan (en tête), le plan adverse (combos + brouillon), les
   3 cartes de la ronde (aisance, correction, tactiques) et le « qui tue qui ».
2. Les `analyse.md` des deux listes (lien dans le fichier) : sections plan, ressources/PC, forces et faiblesses,
   scénarios. Lis seulement les sections utiles (`grep -n "^## "`).
3. Si un point de règle décide du match : l'aide de jeu `data/2026-27 L3 Aller/Aides de jeu/<équipe>/<joueur> (fr-split-simple).json`
   (avec `jq`/`python -c`, jamais en entier).
4. La méthode : `.claude/skills/match-analysis/SKILL.md`. Les principes et les règles de lecture : `.claude/skills/l3-matchups/SKILL.md`
   (« Principes stratégiques », « Règles de jeu », « Scénarios : règles de lecture »).

## Règles

- Les chiffres viennent du fichier : ne les recalcule pas. Ton apport, c'est ce que le moteur ne voit pas : tempo
  (qui arrive au contact quand), lecture par composantes (château + aile), écrans, contre-charge, menaces de
  set-up, budget de points de commandement des deux camps, Anti-X, conditions des combos, cartes de la ronde.
- **Tempo R1-R2** : chaque ligne de plan qui fait charger une unité au R1 ou au R2 (la nôtre ou l'adverse) doit
  tenir dans la section « Tempo R1-R2 » du fichier (armées à 18" au déploiement, portée avec mouvements activés et
  course du R1). Une unité qui ne charge pas au R1 court : compte-le. Contre une armée lente, dis si l'on peut
  refuser le contact (recul nécessaire) et ce que ça coûte en objectifs ; courir = ni tir ni charge à ce tour,
  donc préfère les esquives sans course de la section (téléportation au tour adverse ou en fin de tour) ; seules exceptions, une téléportation ou
  une réserve (charge de 9" = pari, sauf téléportation lancée au tour adverse). Écris le round de chaque « tour
  adverse » (R1, R2+).
- Une charge à 9" est un pari ; un set-up au tour adverse donne une vraie menace (mouvement puis charge) ;
  un objectif reste acquis tant qu'il n'est pas repris ; le contrôle se compte après les combats.
- Écris « pts de victoire » et « points de vie », jamais « PV ».
- Si ta lecture contredit la grille d'au moins 3 pts, donne `score_propose` (entier, vu de notre joueur) et la raison.
  Ne modifie aucun fichier du dépôt.
- Une hypothèse = une condition dont dépend ta lecture (« si Cromba prend Itzl… », « si le Slann reste en retrait… »).
  Mets en `a_verifier` les points de règle ou de liste que tu n'as pas pu trancher.
- Concis : `resume` 3-5 phrases ; 3-6 éléments par liste ; une phrase par carte.

## Sortie

Un seul fichier JSON, au chemin donné dans ta mission, clé `"<notre joueur>|<joueur adverse>"` pour chacune des 6 paires :

```json
{
  "Hibou_2|Cromba": {
    "auteur": "claude (agent, à valider)",
    "date": "AAAA-MM-JJ",
    "confiance": "haute|moyenne|basse — pourquoi en une phrase",
    "resume": "…",
    "score_propose": {"valeur": 3, "raison": "…"},
    "plan_de_match": ["R1 : …", "R2 : …", "…"],
    "hypotheses": ["…"],
    "bascule": ["ce qui fait basculer le match, dans un sens ou dans l'autre"],
    "cartes": {"Cavernes": "…", "Fuir la Côte": "…", "Puissance": "…"},
    "a_verifier": ["…"]
  }
}
```

`score_propose` est facultatif ; les clés de `cartes` sont celles de `scenarios.json` (données dans la mission).
Termine par un compte rendu de 5 lignes maximum : paires faites, scores proposés, points à vérifier.
