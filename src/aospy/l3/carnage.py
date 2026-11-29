"""Matchups « carnage » (L3 2026-27) : les deux listes tuent vite, vainqueur incertain, gros écart de pts de victoire.

La grille ne voit que le **rapport** des indices d'attrition (`matchups.evaluate` : terme combat =
tanh(log(a/b))) : deux listes qui s'entretuent en deux rounds valent ≈ 0, comme deux listes molles.
L'espérance est la même, mais l'issue réelle part d'un côté ou de l'autre de ±15 : c'est une **variance**.

Intensité d'une paire (0 à 1) :

    c = rampe(min(indice nous, indice eux) ; SEUIL → PLEIN) × (1 − |combat| / COMBAT_MAX)

* indice = `matchups.attrition(…).index` : part de l'armée adverse (pondérée par les points) retirée en un
  round, buffs « tout en place » ; sur les 324 paires L3 du 2026-11-27, le min des deux vaut 0,50 en médiane,
  0,62 au 90e centile, 0,77 au plus haut ;
* le second facteur garde les paires où le combat ne désigne pas déjà un vainqueur.

Écart-type de l'issue ajouté par le carnage : `SIGMA_MAX × c` pts de victoire. Valeurs proposées par Claude
le 2026-11-27, **à valider**.

Usage solveur : `aospy l3 pairing … --carnage chercher|eviter [--risque λ]` → case = score ± λ × σ carnage.
« chercher » quand la ronde s'annonce perdue (la variance est notre chance), « eviter » quand on est devant.
Approximation : le bonus est additif par case, alors que l'écart-type de la ronde ne l'est pas (√Σσ²).
"""

from __future__ import annotations

SEUIL = 0.55  # min des deux indices en dessous duquel il n'y a pas carnage (~ 65e centile L3)
PLEIN = 0.70  # carnage complet (~ 3 % des paires L3)
SIGMA_MAX = 8.0  # pts de victoire d'écart-type ajoutés à un carnage complet
RISQUE = 0.5  # λ par défaut


def intensity(idx_us: float, idx_them: float, combat: float, combat_max: float) -> float:
    """Intensité de carnage 0..1 d'une paire (voir module)."""
    r = min(max((min(idx_us, idx_them) - SEUIL) / (PLEIN - SEUIL), 0.0), 1.0)
    return r * max(0.0, 1.0 - abs(combat) / combat_max)


def pairs(ours, theirs) -> dict[tuple[str, str], tuple[float, float, float]]:
    """(nous, eux) → (intensité, indice nous, indice eux), recalculé depuis la base (~10 s par ronde)."""
    from . import matchups as mx
    from .diag import load

    lists, adj, cache = load()
    out = {}
    for u in ours:
        for t in theirs:
            m = mx.evaluate(lists[u], lists[t], adj, cache)
            ia, ib = m.att_a.index, m.att_b.index
            out[(u, t)] = (intensity(ia, ib, m.combat, mx.COMBAT_MAX), ia, ib)
    return out


def spread(info: dict[tuple[str, str], tuple[float, float, float]]) -> dict[tuple[str, str], float]:
    """σ carnage en pts de victoire par paire."""
    return {k: SIGMA_MAX * v[0] for k, v in info.items()}
