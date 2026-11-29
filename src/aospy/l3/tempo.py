"""Tempo des rounds 1 et 2 : qui peut charger quand, si l'adversaire refuse d'avancer.

Remarque utilisateur (2026-11-27, Martoni – Darkjawz) : une lecture faisait charger les Brutes au tour adverse du
R1, alors qu'à 4" de mouvement elles ne couvrent pas les 18" qui séparent les armées au déploiement. Ce module
donne aux lectures rédigées la portée réelle de chaque chargeur, tirée de la couche 4 (`assault.Threat`) :

* **R1 depuis le déploiement** : mouvement + meilleur mouvement activé (Mighty Destroyers…) + charge réussie à 50 %
  avec les bonus d'une fois par bataille (+ course si « courir et charger ») ≥ `ENGAGE_GAP_ROUND1` (18") ;
* **R2 contre un refus** : l'adversaire reste dans sa zone ; le chargeur a couru au R1 (mouvement + activé + D6),
  puis rejoue mouvement + activé + charge ; le mouvement d'une fois par bataille compte une fois ;
* **recul nécessaire** : ce que le refus doit reculer pendant son tour du R1 pour rester hors de portée du R2 (un
  seul tour s'il subit le double tour), comparé à son mouvement moyen + course ;
* **réserve / téléportation** : posé à plus de 9", P(charge de 9") avec les bonus de la liste — un pari
  (`charge-9-is-a-gamble`) ; une téléportation lancée pendant le tour adverse (Intervention Magique) donne en
  revanche toute la portée R1 au tour suivant.

Hypothèses : bulles de bonus tenues ; un mouvement d'armée 1×/tour ne sert qu'une unité (portées par unité) ; pas
de décor ni d'écran sur la route.
"""

from __future__ import annotations

from ..analysis.layers.assault import RUN_INCHES
from ..analysis.layers.marriage import ENGAGE_GAP_ROUND1

TOP = 3


def reach_r1(t) -> float:
    return t.peak + max(t.extra, t.extra_once) + (RUN_INCHES if t.run_charge else 0.0)


def reach_r2(t) -> float:
    advance = t.move + t.extra + RUN_INCHES
    return advance + t.peak + t.extra + t.extra_once + (RUN_INCHES if t.run_charge else 0.0)


def _units(al) -> list:
    return list(al.l4.threats.values()) if al.l4 is not None else []


def _names(ts, value, pts) -> str:
    """« A, B, C 20" (+N) » : unités groupées par portée arrondie, les plus chères d'abord."""
    groups: dict[str, list] = {}
    for t in ts:
        groups.setdefault(value(t), []).append(t)
    out = []
    for v, g in groups.items():
        g.sort(key=lambda t: -pts.get(t.unit.removesuffix(" (renforcé)"), 0))
        more = f" (+{len(g) - TOP})" if len(g) > TOP else ""
        out.append(", ".join(t.unit for t in g[:TOP]) + f"{more} {v}")
    return " ; ".join(out[:TOP])


def _ways(al) -> tuple:
    return al.l4.teleports if al.l4 is not None else ()


def _freq(w) -> str:
    return "1×/bataille" if w.per_battle else ""


def _way_label(w, hit=None, pts=None) -> str:
    names = [t.unit for t in hit] if hit else list(w.units)
    if pts:
        names.sort(key=lambda n: -pts.get(n.removesuffix(" (renforcé)"), 0))
    more = f" +{len(names) - TOP}" if len(names) > TOP else ""
    tags = ", ".join(x for x in (f"{w.p:.0%}" if w.p < 1 else "", _freq(w)) if x)
    return f"{w.name} ({', '.join(names[:TOP])}{more}" + (f" ; {tags}" if tags else "") + ")"


def _escapes(dfn) -> str:
    """Retraits du camp qui refuse utilisables avant la charge adverse : au tour adverse, en fin de notre tour, ou un
    sort de notre tour lancé en Intervention Magique."""
    ws = [w for w in _ways(dfn) if w.timing in ("reaction", "end") or w.intervention]
    return " ; ".join(_way_label(w) for w in ws)


def side_lines(att, dfn) -> list[str]:
    """Portées de `att` (chargeur) face à `dfn` qui refuse d'avancer."""
    ts = _units(att)
    if not ts:
        reason = "couche 4 absente" if att.l4 is None else "aucun chargeur de mêlée"
        return [f"- *{att.player}* : {reason}."]
    gap = ENGAGE_GAP_ROUND1
    pts: dict[str, int] = {}
    for e in att.entries:
        pts[e.unit.name] = max(pts.get(e.unit.name, 0), e.points)
    inch1 = lambda t: f'{reach_r1(t):.0f}"'  # noqa: E731
    inch2 = lambda t: f'{reach_r2(t):.0f}"'  # noqa: E731
    r1 = sorted(ts, key=reach_r1, reverse=True)
    r2 = sorted(ts, key=reach_r2, reverse=True)
    ok1 = [t for t in r1 if reach_r1(t) >= gap]
    if ok1:
        first = "charge possible depuis le déploiement : " + _names(ok1, inch1, pts)
    else:
        run1 = max(t.move + t.extra + RUN_INCHES for t in ts)
        first = (f'aucune charge depuis le déploiement (meilleure portée {reach_r1(r1[0]):.0f}" : {r1[0].unit}, '
                 f'{gap:g}" requis) ; ce R1 sans charge sert à courir : jusqu\'à ~{run1:.0f}" gagnés '
                 "(mouvement + mouvement activé + course ; ni tir ni charge à ce tour), comptés dans la portée du R2")
    ok2 = [t for t in r2 if reach_r2(t) >= gap]
    if ok2:
        best = reach_r2(ok2[0])
        back = best - gap
        walk, flee = dfn.avg_move, dfn.avg_move + RUN_INCHES
        if walk >= back:
            how = f'possible sans courir (mouvement moyen {walk:.0f}"), tir conservé'
        elif flee >= back:
            how = f'seulement en courant ({flee:.0f}" avec la course) : ni tir ni charge à ce tour'
        else:
            how = f'impossible même en courant ({flee:.0f}")'
        second = ("contre un refus : " + _names(ok2, inch2, pts)
                  + f' ; pour rester hors de portée, {dfn.player} doit reculer de ~{back:.0f}" à son tour du R1 : '
                  + how + ", en cédant ses objectifs avancés")
        dodge = _escapes(dfn)
        if dodge:
            second += f' ; esquive sans courir : {dodge} — à poser à plus de {reach_r1(r1[0]):.0f}" du chargeur'
    else:
        second = (f'même contre un refus, aucune charge au R2 (meilleure portée {reach_r2(r2[0]):.0f}" : '
                  f"{r2[0].unit}) : {att.player} doit avancer deux tours sous le tir, première charge au R3")
    out = [f"- *{att.player}* — R1 : {first}.", f"  R2 {second}."]
    by = {t.unit.removesuffix(" (renforcé)"): t for t in ts}
    own, later = [], []
    for w in _ways(att):
        hit = [by[u] for u in w.units if u in by]
        if not hit:
            continue
        lab = _way_label(w, hit, pts)
        if w.timing == "own":
            own.append(lab + f' : charge de 9" {max(t.p9 for t in hit):.0%}')
        if w.timing != "own" or w.intervention:
            later.append(lab + f' : portée {max(reach_r1(t) for t in hit):.0f}" au tour suivant')
    if own:
        out.append('  Pose dans son tour (pas de mouvement après la pose, charge de 9" = pari) : '
                   + " ; ".join(own) + ".")
    if later:
        out.append("  Pose au tour adverse ou en fin de tour (Intervention Magique pour un sort, 1 PC) : vraie menace "
                   "depuis le point d'arrivée — " + " ; ".join(later) + ".")
    extras = sorted({(t.extra, t.extra_once) for t in ts if t.extra or t.extra_once}, reverse=True)
    if extras:
        e, o = extras[0]
        out.append(f'  Mouvements activés comptés : {e:g}" par tour' + (f', {o:g}" une fois par bataille' if o else "")
                   + " (meilleure unité ; une aptitude d'armée 1×/tour ne sert qu'une unité).")
    return out


def lines(a, b) -> list[str]:
    """Bloc « Tempo R1-R2 » d'une paire (nous `a`, eux `b`)."""
    return [
        f'**Tempo R1-R2** (armées à {ENGAGE_GAP_ROUND1:g}" au déploiement ; « refus » = l\'adversaire reste dans sa '
        "zone ; portée = mouvement + mouvements activés + charge réussie à 50 % avec les bonus de la liste) :",
        "",
        *side_lines(b, a),
        *side_lines(a, b),
        "",
    ]
