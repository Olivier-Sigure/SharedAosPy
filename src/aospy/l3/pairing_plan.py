"""Plan d'appariement détaillé d'une ronde L3 : défenseurs anticipés sur les 3 maps et déroulés probables justifiés.

Complète `aospy l3 pairing` (qui ne donne que le coup de l'étape en cours) :

  1. grilles des 3 maps (score de chaque partie, contres au combat marqués †) ;
  2. défenseurs anticipés map par map, des deux côtés (garantie du défenseur = 2e pire case, le défenseur
     choisissant entre les 2 attaquants adverses ; contres = terme combat ≤ −3), méthode prioritaire
     (skill `pairing-analysis`) comparée au solveur ;
  3. étape 1 en détail : notre défenseur, nos attaquants contre chacun de leurs défenseurs plausibles,
     notre choix devant chaque paire d'attaquants qu'ils peuvent poser ;
  4. déroulés complets (map 1 → map 2 → map 3) : ligne principale du solveur, puis leurs écarts plausibles
     (autre défenseur, autre paire d'attaquants, autre défenseur en map 2), chacun avec les 6 parties, le
     total, le coût de l'écart pour eux et la justification de chaque coup.

Les coups adverses « plausibles » ne viennent pas seulement du solveur : leur capitaine n'a pas notre grille,
on garde donc aussi ses meilleures options selon sa propre lecture simple (garantie du défenseur).

`--defenseur N:LISTE` (répétable) : notre défenseur de map 1 de la ronde N est imposé par le capitaine ; le
plan déroule ce choix (valeur = sa garantie, pire réponse adverse) et garde la table du solveur libre en §3.

Usage : aospy l3 plan-appariement --team Melusior [--ronde N ...] [--mode mixte|prudent] [--out DIR]
        [--defenseur N:LISTE ...]
Sortie : scratch/output/appariement/L3 aller/<équipe>/Ronde N - contre <adversaire>.md + index.
"""

from __future__ import annotations

import argparse
import json
from functools import lru_cache
from pathlib import Path

from .pairing import Pairing, _find, sgn
from .pairing_scores import build_input
from .scenarios import BASE, FILE_NAME

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "scratch" / "output" / "appariement" / "L3 aller"
COUNTER = -3.0  # terme combat ≤ −3 pour nous = contre (skill pairing-analysis)
MAX_LINES = 6  # ligne principale + 5 écarts au plus


# --- données annexes ------------------------------------------------------------------------


def archetypes() -> dict[str, str]:
    out = {}
    for f in (BASE / "Données" / "combos").glob("*.json"):
        for p, v in json.loads(f.read_text(encoding="utf-8")).items():
            if isinstance(v, dict) and v.get("archetype"):
                out[p] = v["archetype"]
    return out


def combat_terms(pairs) -> dict[tuple[str, str], float]:
    """Terme combat du moteur (vu de nous) pour chaque paire ; vide si la base est indisponible."""
    try:
        from . import diag
        from . import matchups as mx

        lists, adj, cache = diag.load()
        return {(u, t): mx.evaluate(lists[u], lists[t], adj, cache).combat for u, t in pairs}
    except Exception as exc:  # noqa: BLE001 — le plan reste utile sans le terme combat
        print(f"(terme combat indisponible : {exc})")
        return {}


def pct(p):
    return f"{p:.0%}"


# --- le plan ----------------------------------------------------------------------------------


class Plan:
    def __init__(self, inp, mode, combat, arch, forced=None):
        self.inp, self.maps = inp, list(inp.maps)
        self.forced = forced  # notre défenseur de map 1 imposé (capitaine), sinon None
        self.P = Pairing(inp.at, inp.ours, inp.theirs, inp.maps, mode)
        self.solve = self.P.solve
        self.combat, self.arch = combat, arch
        self.att = lru_cache(maxsize=None)(self.P.attackers)
        self.dfn = lru_cache(maxsize=None)(self.P.defenders)
        self.U0, self.T0 = frozenset(inp.ours), frozenset(inp.theirs)

    def sc(self, u, t, m):
        return self.inp.at(u, t, self.maps[m])

    def counters(self, u, pool):
        """Leurs listes de `pool` qui battent `u` au combat."""
        return [t for t in pool if self.combat.get((u, t), 0) <= COUNTER]

    def our_guarantee(self, d, pool, m):
        """Notre défenseur d : ils posent leurs 2 pires pour nous, d prend la moins mauvaise = 2e pire case."""
        v = sorted(self.sc(d, t, m) for t in pool)
        return v[1] if len(v) > 1 else v[0]

    def their_guarantee(self, e, pool, m):
        """Leur défenseur e : nous posons nos 2 meilleurs, e prend le moins bon pour lui = notre 2e meilleure case."""
        v = sorted((self.sc(u, e, m) for u in pool), reverse=True)
        return v[1] if len(v) > 1 else v[0]

    # --- un coup d'étape, résolu par le solveur ---
    def step(self, U, T, s, dev=None):
        """Un coup complet de l'étape s (0 ou 1) ; `dev` force leurs choix : {'e':…, 'B':…, 'e2':…, 'B2':…}."""
        dev = dev or {}
        tag = "" if s == 0 else "2"
        M, Ds, Es = self.dfn(U, T)
        v, x, y = self.solve(M)
        x_free = x
        if s == 0 and self.forced:  # choix imposé : stratégie pure, valeur = sa garantie
            i = Ds.index(self.forced)
            x, v = [1.0 if k == i else 0.0 for k in range(len(Ds))], min(M[i])
        d = Ds[max(range(len(Ds)), key=lambda i: x[i])]
        e_star = Es[max(range(len(Es)), key=lambda j: y[j])]
        e = dev.get("e" + tag, e_star)
        pe = y[Es.index(e)]
        Ma, As, Bs = self.att(U, T, d, e)
        va, xa, ya = self.solve(Ma)
        A = As[max(range(len(As)), key=lambda i: xa[i])]
        B_star = Bs[max(range(len(Bs)), key=lambda j: ya[j])]
        B = dev.get("B" + tag, B_star)
        pB = ya[Bs.index(B)]
        Mp = self.P.picks(U, T, d, e, A, B)
        vp, xp, yp = self.solve(Mp)
        b = B[max(range(2), key=lambda i: xp[i])]
        a = A[max(range(2), key=lambda j: yp[j])]
        pa = yp[A.index(a)]
        return dict(
            s=s,
            U=U,
            T=T,
            d=d,
            e=e,
            e_star=e_star,
            pe=pe,
            A=A,
            B=B,
            B_star=B_star,
            pB=pB,
            b=b,
            a=a,
            pa=pa,
            value=v,
            xd=dict(zip(Ds, x)),
            xd_free=dict(zip(Ds, x_free)),
            v_free=self.solve(M)[0],
            ye=dict(zip(Es, y)),
            Mp=Mp,
            xa=dict(zip(As, xa)),
            ya=dict(zip(Bs, ya)),
            Ma=Ma,
            As=As,
            Bs=Bs,
        )

    def line(self, dev=None):
        """Déroulé complet : 2 étapes puis la map 3 ; renvoie (étapes, parties, proba de leurs coups)."""
        U, T = self.U0, self.T0
        games, steps, prob = [], [], 1.0
        for s in (0, 1):
            st = self.step(U, T, s, dev)
            steps.append(st)
            prob *= st["pe"] * st["pB"] * st["pa"]
            games += [(st["d"], st["b"], s, "notre défenseur"), (st["a"], st["e"], s, "notre attaquant")]
            if s == 0:
                U, T = U - {st["d"], st["a"]}, T - {st["e"], st["b"]}
            else:
                (a2,) = set(st["A"]) - {st["a"]}
                (b2,) = set(st["B"]) - {st["b"]}
                (ou,) = U - {st["d"]} - set(st["A"])
                (ot,) = T - {st["e"]} - set(st["B"])
                games += [
                    (ou, b2, 2, "notre oublié contre leur rejeté"),
                    (a2, ot, 2, "notre rejeté contre leur oublié"),
                ]
                st.update(ou=ou, ot=ot, a2=a2, b2=b2)
        return steps, games, prob

    def total(self, games):
        return sum(self.sc(u, t, m) for u, t, m, _ in games)


# --- rendu ------------------------------------------------------------------------------------


def grid_table(pl: Plan, m):
    T = sorted(pl.T0)
    out = [f"| {pl.maps[m]} | " + " | ".join(T) + " | Moy. | 2e pire (déf.) |", "|---" * (len(T) + 3) + "|"]
    for u in sorted(pl.U0):
        cells = []
        for t in T:
            c = f"{sgn(pl.sc(u, t, m))}" + ("†" if pl.combat.get((u, t), 0) <= COUNTER else "")
            cells.append(c)
        mean = sum(pl.sc(u, t, m) for t in T) / len(T)
        out.append(f"| **{u}** | " + " | ".join(cells) + f" | {sgn(mean)} | {sgn(pl.our_guarantee(u, T, m))} |")
    their = [sgn(-pl.their_guarantee(t, pl.U0, m)) for t in T]
    out.append("| *leur garantie en défense* | " + " | ".join(their) + " | | |")
    return out


def defenders_section(pl: Plan, main_steps):
    U, T = sorted(pl.U0), sorted(pl.T0)
    out = ["## 2. Défenseurs anticipés sur les 3 maps", ""]
    out.append(
        "Garantie du défenseur = sa 2e pire case sur la map (il choisit entre les 2 attaquants adverses). "
        "Contres = listes adverses qui le battent au combat (≤ −3). Map 2 : calcul contre les 6, à "
        "relire contre les 4 qui restent."
    )
    out.append("")
    out.append(
        "| Notre liste | "
        + " | ".join(f"Garantie {pl.maps[m]}" for m in (0, 1))
        + f" | Moy. {pl.maps[2]} | Contres au combat |"
    )
    out.append("|---|---|---|---|---|")
    for u in sorted(U, key=lambda u: -pl.our_guarantee(u, T, 0)):
        c = pl.counters(u, T)
        out.append(
            f"| {u} | {sgn(pl.our_guarantee(u, T, 0))} | {sgn(pl.our_guarantee(u, T, 1))} | "
            f"{sgn(sum(pl.sc(u, t, 2) for t in T) / 6)} | {', '.join(c) or '—'} ({len(c)}) |"
        )
    out.append("")
    out.append("| Leur liste | " + " | ".join(f"Garantie {pl.maps[m]} (pour eux)" for m in (0, 1)) + " |")
    out.append("|---|---|---|")
    for t in sorted(T, key=lambda t: pl.their_guarantee(t, U, 0)):
        out.append(f"| {t} | {sgn(-pl.their_guarantee(t, U, 0))} | {sgn(-pl.their_guarantee(t, U, 1))} |")
    out.append("")

    # lecture map par map
    rank = {m: sorted(U, key=lambda u: -pl.our_guarantee(u, T, m)) for m in (0, 1)}
    trank = {m: sorted(T, key=lambda t: pl.their_guarantee(t, U, m)) for m in (0, 1)}
    s1 = main_steps[0]
    d1 = s1["d"]
    out.append(
        f"**Map 1 ({pl.maps[0]})** — nos meilleurs défenseurs : {', '.join(rank[0][:3])} ; "
        f"les leurs (lecture simple) : {', '.join(trank[0][:3])}. "
        + (
            f"Nous : **{d1} imposé** (capitaine ; solveur libre : "
            + ", ".join(f"{u} {pct(p)}" for u, p in sorted(s1["xd_free"].items(), key=lambda t: -t[1]) if p > 0.005)
            + ")"
            if pl.forced
            else f"Solveur : nous {d1} ({pct(s1['xd'][d1])})"
        )
        + f", eux {s1['e_star']} ({pct(s1['ye'][s1['e_star']])})."
    )
    # méthode prioritaire
    prio = next((u for u in rank[0] if len(pl.counters(u, T)) < 2), None)
    if prio is None:
        out.append("Méthode prioritaire : aucune liste n'a moins de 2 contres → défenseur sacrifié (cf. skill).")
    elif prio == d1:
        out.append(
            f"Méthode prioritaire : {prio} (meilleure garantie avec < 2 contres) — **même choix que le solveur**."
        )
    elif pl.forced:
        out.append(
            f"Méthode prioritaire : {prio} (garantie {sgn(pl.our_guarantee(prio, T, 0))}, "
            f"{len(pl.counters(prio, T))} contre(s)) ; défenseur imposé {d1} (garantie "
            f"{sgn(pl.our_guarantee(d1, T, 0))}, {len(pl.counters(d1, T))} contre(s))."
        )
    else:
        out.append(
            f"Méthode prioritaire : {prio} (garantie {sgn(pl.our_guarantee(prio, T, 0))}, "
            f"{len(pl.counters(prio, T))} contre(s)) ≠ solveur {d1} : le solveur garde {prio} parce que "
            f"{_why_keep(pl, prio, main_steps)}."
        )
    s2 = main_steps[1]
    rem = sorted(s2["U"])
    best2 = sorted(rem, key=lambda u: -pl.our_guarantee(u, sorted(s2["T"]), 1))
    out.append("")
    out.append(
        f"**Map 2 ({pl.maps[1]})** — meilleurs défenseurs sur la map (contre les 6) : {', '.join(rank[1][:3])}. "
        f"Dans la ligne principale il nous reste {', '.join(rem)} : garantie contre leurs 4 restants "
        + ", ".join(f"{u} {sgn(pl.our_guarantee(u, sorted(s2['T']), 1))}" for u in best2)
        + f" → solveur : **{s2['d']}** ({pct(s2['xd'][s2['d']])})."
    )
    M2, D2, E2 = pl.dfn(s2["U"], s2["T"])
    floors = {D2[i]: min(M2[i]) for i in range(len(D2))}
    out.append(
        "Valeur de la ronde selon notre défenseur de map 2 (pire réponse) : "
        + ", ".join(f"{u} {sgn(floors[u])}" for u in sorted(floors, key=lambda u: -floors[u]))
        + "."
    )
    if best2[0] != s2["d"]:
        g = best2[0]
        cells = sorted(s2["T"], key=lambda t: -pl.sc(g, t, 1))
        out.append(
            f"Pourquoi pas {g} (meilleure garantie) ? Il vaut plus en attaque ou en oublié : ses cases "
            + ", ".join(f"{t} {sgn(pl.sc(g, t, 1))}" for t in cells)
            + f" — le poser en défense laisserait {s2['d']} attaquer ou finir en map 3 sur une mauvaise case. "
            f"Écart entre les deux défenseurs : {abs(floors[g] - floors[s2['d']]):.1f} pt"
            + (
                " (< 1 pt : indifférent, choisir au confort du joueur)."
                if abs(floors[g] - floors[s2["d"]]) < 1
                else "."
            )
        )
    if rank[1][0] == d1:
        out.append(
            f"⚠ {d1} est aussi notre meilleur défenseur de map 2 : le défendre en map 1 le brûle ; "
            f"le solveur l'accepte car la map 1 rapporte plus ({_cmp_maps(pl, d1, T)})."
        )
    elif rank[1][0] in (s1["a"],):
        out.append(
            f"⚠ {rank[1][0]}, meilleur défenseur de map 2, part en attaque à l'étape 1 dans la ligne principale."
        )
    else:
        out.append(
            f"{rank[1][0]} est notre meilleur défenseur de map 2 : ne pas l'envoyer en attaque à l'étape 1 sauf "
            f"case très favorable."
        )
    out.append(f"Leurs défenseurs probables en map 2 : {', '.join(trank[1][:3])} (lecture simple).")
    out.append("")
    out.append(
        f"**Map 3 ({pl.maps[2]})** — pas de défenseur : notre *oublié* (liste jamais posée à l'étape 2) "
        f"joue leur attaquant rejeté par notre défenseur, notre attaquant rejeté joue leur oublié. "
        f"Listes à l'aise sur {pl.maps[2]} (moyenne) : "
        + ", ".join(
            f"{u} {sgn(sum(pl.sc(u, t, 2) for t in T) / 6)}"
            for u in sorted(U, key=lambda u: -sum(pl.sc(u, t, 2) for t in T))[:3]
        )
        + " — ce sont les bonnes candidates pour rester en main à l'étape 2."
    )
    out.append("")
    return out


def _cmp_maps(pl, u, T):
    return f"garantie {pl.maps[0]} {sgn(pl.our_guarantee(u, T, 0))}, {pl.maps[1]} {sgn(pl.our_guarantee(u, T, 1))}"


def _why_keep(pl, u, steps):
    s1 = steps[0]
    if u in s1["A"]:
        return f"{u} est plus utile en attaque contre {s1['e']} ({sgn(pl.sc(u, s1['e'], 0))})"
    if u == steps[1]["d"]:
        return f"il le réserve pour défendre la map 2 ({pl.maps[1]})"
    return "sa valeur d'ensemble (garanties et cases d'attaque des autres) est meilleure ainsi"


def pairs_label(p):
    return " + ".join(p)


def step1_section(pl: Plan, main):
    s = main
    U, T, d = s["U"], s["T"], s["d"]
    out = [f"## 3. Étape 1 ({pl.maps[0]}) en détail", ""]
    out.append("### Notre défenseur")
    out.append("")
    if pl.forced:
        out.append(
            f"**Défenseur imposé : {d}** (choix du capitaine). Valeur de ronde garantie {sgn(s['value'])} "
            f"(pire réponse adverse), contre {sgn(s['v_free'])} pour le solveur libre : coût "
            f"{s['v_free'] - s['value']:.1f} pt. Colonne « Proba. » = solveur libre, pour comparaison."
        )
        out.append("")
    out.append("| Notre défenseur | Garantie (2e pire) | Contres | Valeur solveur (pire réponse) | Proba. mixte |")
    out.append("|---|---|---|---|---|")
    M, Ds, Es = pl.dfn(U, T)
    for i in sorted(range(len(Ds)), key=lambda i: -min(M[i])):
        u = Ds[i]
        w = min(range(len(Es)), key=lambda j: M[i][j])
        out.append(
            f"| {u} | {sgn(pl.our_guarantee(u, sorted(T), 0))} | {len(pl.counters(u, T))} | "
            f"{sgn(M[i][w])} (si {Es[w]}) | {pct(s['xd_free'][u])} |"
        )
    out.append("")
    worst = sorted(T, key=lambda t: pl.sc(d, t, 0))
    out.append(
        f"**{d} défend.** Ses cases sur {pl.maps[0]} : "
        + ", ".join(f"{t} {sgn(pl.sc(d, t, 0))}" for t in worst)
        + f". Ils lui enverront au pire {worst[0]} + {worst[1]} ; il prendra {worst[1]} "
        f"({sgn(pl.sc(d, worst[1], 0))}). Contres au combat : {', '.join(pl.counters(d, T)) or 'aucun'}."
    )
    alt = [u for u in Ds if u != d and s["xd"][u] > 0.05]
    if alt and not pl.forced:
        mix = ", ".join(f"{u} ({pct(s['xd'][u])})" for u in alt)
        out.append(
            f"Le solveur mélange avec {mix} : contre leur meilleur jeu ces choix rapportent autant ; les tirer au "
            f"sort (ou trancher sur le confort des joueurs) nous rend imprévisibles."
        )
    out.append("")

    # leurs défenseurs plausibles
    out.append("### Leur défenseur : hypothèses et nos attaquants")
    out.append("")
    cands = [e for e in sorted(Es, key=lambda e: -s["ye"][e]) if s["ye"][e] > 0.05]
    for e in sorted(T, key=lambda t: pl.their_guarantee(t, U, 0)):
        if e not in cands and len(cands) < 3:
            cands.append(e)
    for e in cands:
        Ma, As, Bs = pl.att(U, T, d, e)
        va, xa, ya = pl.solve(Ma)
        order = sorted(range(len(As)), key=lambda i: -min(Ma[i]))
        best = As[max(range(len(As)), key=lambda i: xa[i])]
        cells = sorted((u for u in U - {d}), key=lambda u: -pl.sc(u, e, 0))
        src = f"solveur {pct(s['ye'][e])}" if s["ye"][e] > 0.005 else "lecture simple de leur capitaine"
        out.append(
            f"**Si {e} défend** ({src}, valeur de ronde {sgn(va)}) : nos cases contre lui — "
            + ", ".join(f"{u} {sgn(pl.sc(u, e, 0))}" for u in cells)
            + "."
        )
        lo = min(best, key=lambda u: pl.sc(u, e, 0))
        if pl.sc(cells[0], e, 0) < 0:
            out.append(
                f"   {e} bat toutes nos listes : on lui envoie les deux dont on a le moins besoin ailleurs "
                f"(sacrifice), pour garder nos bonnes cases pour leurs autres listes."
            )
        out.append(
            f"→ proposer **{pairs_label(best)}** : {e} prendra a priori {lo} ({sgn(pl.sc(lo, e, 0))}), "
            f"l'autre revient en main. Autres paires : "
            + "; ".join(f"{pairs_label(As[i])} plancher {sgn(min(Ma[i]))}" for i in order[:3] if As[i] != best)
            + "."
        )
        kept = sorted(U - {d} - set(best))
        out.append(f"   Restent en main : {', '.join(kept)} — " + _reserve_note(pl, kept, T - {e}) + ".")
        out.append("")
    return out


def _reserve_note(pl, kept, T):
    g = sorted(kept, key=lambda u: -pl.our_guarantee(u, sorted(T), 1))
    return f"meilleur défenseur map 2 parmi eux : {g[0]} (garantie {sgn(pl.our_guarantee(g[0], sorted(T), 1))})"


def their_attackers_table(pl: Plan, s):
    """Toutes leurs paires d'attaquants contre notre défenseur, et notre choix."""
    U, T, d, e, A = s["U"], s["T"], s["d"], s["e"], s["A"]
    Ma, As, Bs = s["Ma"], s["As"], s["Bs"]
    i = As.index(A)
    out = [
        f"### Leurs attaquants contre {d} (ligne : eux {e} défend, nous proposons {pairs_label(A)})",
        "",
        "| Leur paire | Proba. | Valeur de ronde | Notre choix | Case | Pourquoi |",
        "|---|---|---|---|---|---|",
    ]
    rows = sorted(range(len(Bs)), key=lambda j: Ma[i][j])
    for j in rows[:8]:
        B = Bs[j]
        Mp = pl.P.picks(U, T, d, e, A, B)
        vp, xp, yp = pl.solve(Mp)
        b = B[max(range(2), key=lambda k: xp[k])]
        o = B[0] if b == B[1] else B[1]
        why = f"{o} {sgn(pl.sc(d, o, 0))} sur {d}" + (
            "" if pl.sc(d, b, 0) >= pl.sc(d, o, 0) else f", mais {b} renvoyé en main nous coûterait plus tard"
        )
        out.append(
            f"| {pairs_label(B)} | {pct(s['ya'][B])} | {sgn(Ma[i][j])} | {d} prend **{b}** | "
            f"{sgn(pl.sc(d, b, 0))} | {why} |"
        )
    out += ["", f"*8 paires les plus dures pour nous sur {len(Bs)} ; valeur = somme attendue des 6 parties.*", ""]
    return out


def line_text(pl: Plan, title, steps, games, prob, ref_total, note=""):
    tot = pl.total(games)
    out = [f"### {title}", ""]
    if note:
        out += [note, ""]
    out.append(
        f"Total attendu : **{sgn(tot)}**"
        + (f" (ligne principale {sgn(ref_total)})" if ref_total is not None else "")
        + f" · probabilité de leurs coups selon le solveur : {pct(prob)}"
    )
    out.append("")
    for st in steps:
        m = st["s"]
        d, e, A, B, a, b = st["d"], st["e"], st["A"], st["B"], st["a"], st["b"]
        o_b = B[0] if b == B[1] else B[1]
        out.append(f"**Map {m + 1} ({pl.maps[m]})**")
        out.append(
            f"- Défenseurs : nous **{d}** ({pct(st['xd'][d])}), eux **{e}**"
            + (f" (leur choix probable : {st['e_star']})" if e != st["e_star"] else f" ({pct(st['pe'])})")
            + "."
        )
        out.append(
            f"- Nous proposons {pairs_label(A)} contre {e} ("
            + ", ".join(f"{u} {sgn(pl.sc(u, e, m))}" for u in A)
            + ") ; ils proposent "
            f"{pairs_label(B)} contre {d} (" + ", ".join(f"{t} {sgn(pl.sc(d, t, m))}" for t in B) + ")."
        )
        out.append(
            f"- {d} choisit **{b}** ({sgn(pl.sc(d, b, m))}) plutôt que {o_b} ({sgn(pl.sc(d, o_b, m))})"
            + _pick_reason(pl, st, b, o_b)
            + f" ; {e} choisit **{a}** ({sgn(pl.sc(a, e, m))})."
        )
        if m == 1:
            out.append(
                f"- Map 3 ({pl.maps[2]}) : notre oublié {st['ou']} contre leur rejeté {st['b2']} "
                f"({sgn(pl.sc(st['ou'], st['b2'], 2))}) ; notre rejeté {st['a2']} contre leur oublié {st['ot']} "
                f"({sgn(pl.sc(st['a2'], st['ot'], 2))})."
            )
        out.append("")
    out.append("| Map | Nous | Eux | Score | Rôle |")
    out.append("|---|---|---|---|---|")
    # attaquant écarté entre parenthèses : celui que le défenseur n'a pas pris
    other = {}
    for st in steps:
        (ob,) = set(st["B"]) - {st["b"]}
        (oa,) = set(st["A"]) - {st["a"]}
        other[(st["s"], "notre défenseur")] = ("", f" ({ob})")
        other[(st["s"], "notre attaquant")] = (f" ({oa})", "")
    for u, t, m, role in games:
        xu, xt = other.get((m, role), ("", ""))
        out.append(f"| {pl.maps[m]} | {u}{xu} | {t}{xt} | {sgn(pl.sc(u, t, m))} | {role} |")
    out += ["", "*Entre parenthèses : l'autre attaquant posé, que le défenseur n'a pas pris (il revient en main, "
            "ou devient le rejeté en map 2).*", ""]
    return out


def _pick_reason(pl, st, b, o):
    m = st["s"]
    if pl.sc(st["d"], b, m) >= pl.sc(st["d"], o, m):
        return ", meilleure case"
    return (
        f" : case moins bonne, mais {o} renvoyé en main serait pire pour nous ensuite "
        f"(il frapperait mieux nos listes restantes)"
    )


def alternatives(pl: Plan, main_steps):
    """Écarts adverses plausibles : (titre, dev, note)."""
    s1, s2 = main_steps
    U, T = s1["U"], s1["T"]
    alts = []
    es = [e for e in sorted(s1["ye"], key=lambda e: -s1["ye"][e]) if e != s1["e"] and s1["ye"][e] > 0.05]
    simple = [t for t in sorted(T, key=lambda t: pl.their_guarantee(t, U, 0)) if t != s1["e"]]
    for e in (es + [t for t in simple if t not in es])[:2]:
        why = (
            f"le solveur lui donne {pct(s1['ye'][e])}"
            if s1["ye"][e] > 0.005
            else f"leur meilleur défenseur en lecture simple (garantie {sgn(-pl.their_guarantee(e, U, 0))} pour eux)"
        )
        alts.append((f"Ils défendent {e} en map 1", {"e": e}, f"Hypothèse : {why}."))
    Bs = sorted(s1["ya"], key=lambda B: -s1["ya"][B])
    i = s1["As"].index(s1["A"])
    hard = [B for B in sorted(s1["Bs"], key=lambda B: s1["Ma"][i][s1["Bs"].index(B)]) if B != s1["B"]]
    solver2 = [b for b in Bs if b != s1["B"] and s1["ya"][b] > 0.05][:1]
    for B in solver2 + [b for b in hard if b not in solver2][:1]:
        alts.append(
            (
                f"Ils envoient {pairs_label(B)} sur {s1['d']} en map 1",
                {"B": B},
                f"Hypothèse : 2e paire du solveur ({pct(s1['ya'][B])})."
                if B in solver2
                else "Hypothèse : leur 2e paire d'attaquants la plus dure pour nous (la 1re est celle de la ligne A).",
            )
        )
    e2 = [e for e in sorted(s2["ye"], key=lambda e: -s2["ye"][e]) if e != s2["e"]]
    if e2:
        alts.append(
            (
                f"Ils défendent {e2[0]} en map 2",
                {"e2": e2[0]},
                f"Hypothèse : autre défenseur de map 2 ({pct(s2['ye'][e2[0]])} au solveur).",
            )
        )
    return alts


def render(pl: Plan, team, rnd, mode):
    inp = pl.inp
    steps, games, prob = pl.line()
    ref = pl.total(games)
    out = [
        f"# Ronde {rnd} — {team} contre {inp.opponent}",
        "",
        f"Maps : {' · '.join(f'{i + 1}. {m}' for i, m in enumerate(pl.maps))} · solveur {mode}, score = grille + "
        f"scénario (centré) + tactiques · valeur de la ronde **{sgn(steps[0]['value'])}**",
        "",
    ]
    # les 3 grilles en tête de document (demande utilisateur)
    out += [
        "## 1. Grilles des 3 maps",
        "",
        "Score attendu de chaque partie (pts de victoire, vu de nous). † = contre au combat (terme combat ≤ −3). "
        "Dernière ligne : garantie de leur liste en défense (notre 2e meilleure case contre elle, signe vu d'eux).",
        "",
    ]
    for m in range(3):
        out += grid_table(pl, m) + [""]
    out += [f"| Nos listes ({team}) | Leurs listes ({inp.opponent}) |", "|---|---|"]
    for u, t in zip(sorted(pl.U0), sorted(pl.T0)):
        out.append(f"| **{u}** — {pl.arch.get(u, '?')} | **{t}** — {pl.arch.get(t, '?')} |")
    out.append("")
    # stratégie en bref
    s1, s2 = steps
    out += ["## Stratégie en bref", ""]
    out.append(
        f"1. **Map 1 ({pl.maps[0]}) : défendre {s1['d']}**"
        + (f" (choix imposé ; solveur libre {sgn(s1['v_free'])}, coût {s1['v_free'] - s1['value']:.1f} pt)"
           if pl.forced else "")
        + f". Attendu en face : {s1['e_star']}. "
        f"Contre lui, proposer {pairs_label(s1['A'])}. Devant leurs attaquants, {s1['d']} prend la case du "
        f"tableau §3."
    )
    out.append(
        f"2. **Map 2 ({pl.maps[1]}) : défendre {s2['d']}** (ligne principale) ; garder en main pour la map 3 "
        f"une liste à l'aise sur {pl.maps[2]} ({s2['ou']} dans la ligne principale)."
    )
    out.append(
        f"3. Ligne principale : {sgn(ref)} ; détail et écarts plausibles en §4. À la table, relancer "
        f'`aospy l3 pairing --team "{team}" --ronde {rnd} --def NOUS:EUX` puis `--att`, et `--joue` à '
        f"l'étape 2."
    )
    avoid = sorted(((u, t) for u in pl.U0 for t in pl.T0), key=lambda p: min(pl.sc(p[0], p[1], m) for m in range(3)))[
        :4
    ]
    out.append(
        "4. Cases à ne jamais laisser se faire : "
        + ", ".join(f"{u}–{t} ({sgn(min(pl.sc(u, t, m) for m in range(3)))})" for u, t in avoid)
        + "."
    )
    out.append("")
    out += defenders_section(pl, steps)
    out += step1_section(pl, s1)
    out += their_attackers_table(pl, s1)
    out += ["## 4. Déroulés probables (map 1 → map 3)", ""]
    out += line_text(pl, "A. Ligne principale (meilleur jeu des deux côtés)", steps, games, prob, None)
    seen = {tuple(sorted(games))}
    for k, (title, dev, note) in enumerate(alternatives(pl, steps)):
        st, gm, pr = pl.line(dev)
        key = tuple(sorted(gm))
        if key in seen or len(seen) >= MAX_LINES:
            continue
        seen.add(key)
        cost = pl.total(gm) - ref
        note += (
            f" Si nous jouons nos coups les plus probables, cet écart leur {'rapporte' if cost < 0 else 'coûte'} "
            f"{abs(cost):.1f} pt par rapport à la ligne principale"
            + (
                (
                    f" : à craindre — c'est leur meilleure réponse s'ils anticipent {pl.forced} en défense."
                    if pl.forced and dev.get("e")
                    else " : à craindre, c'est pourquoi le solveur mélange nos choix (proba. < 100 %) — "
                    "rester imprévisible."
                )
                if cost < 0
                else "."
            )
        )
        out += line_text(pl, f"{chr(66 + len(seen) - 2)}. {title}", st, gm, pr, ref, note)
    out += [
        "## 5. Confiance",
        "",
        f'Plan tiré de la grille du jour ; avant la ronde, passer `aospy l3 robustesse --team "{team}" --ronde {rnd}'
        + (f" --defenseur {pl.forced}" if pl.forced else "")
        + "` "
        "et relire les cases pivot avec `match-analysis`. Tactiques adverses estimées par le modèle tant que "
        "leurs niveaux ne sont pas écrits.",
        "",
    ]
    return "\n".join(out)


def _pdf(md: Path, titre: str) -> None:
    """PDF d'une ronde à côté de son `.md` (extra `[roster]`), sinon rien."""
    try:
        from ..reports.markdown_pdf import build
    except ImportError:
        return
    build(md.with_suffix(".pdf"), [md], titre=titre)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aospy l3 plan-appariement", description=__doc__.split("\n")[0])
    ap.add_argument("--team", required=True, help="Melusior ou « Vae Victis Vernou »")
    ap.add_argument("--ronde", type=int, nargs="*", help="rondes (défaut : toutes celles jouées)")
    ap.add_argument("--mode", choices=["mixte", "prudent"], default="mixte")
    ap.add_argument(
        "--out", type=Path, default=None, help=f"dossier de sortie (défaut {OUT.relative_to(ROOT)}/<équipe>)"
    )
    ap.add_argument("--defenseur", action="append", default=[], metavar="N:LISTE",
                    help="notre défenseur de map 1 imposé pour la ronde N (répétable)")
    a = ap.parse_args(argv)
    team = _find(a.team, list(FILE_NAME))
    forced = {}
    for f in a.defenseur:
        r, _, name = f.partition(":")
        forced[int(r)] = name
    S = json.loads((BASE / "Données" / "scenarios.json").read_text())
    rondes = a.ronde or [int(r) for r, o in S["calendrier"][team].items() if o]
    out_dir = a.out or OUT / FILE_NAME[team]
    out_dir.mkdir(parents=True, exist_ok=True)
    arch = archetypes()
    index = [
        f"# Plans d'appariement {team} — L3 Centre 2026-27 (aller)",
        "",
        "| Ronde | Adversaire | Valeur | Map 1 : notre défenseur | Leur défenseur attendu | Plan |",
        "|---|---|---|---|---|---|",
    ]
    for r in rondes:
        inp = build_input(team, r)
        if inp is None:
            index.append(f"| {r} | BYE | — | — | — | — |")
            continue
        combat = combat_terms([(u, t) for u in inp.ours for t in inp.theirs])
        pl = Plan(inp, a.mode, combat, arch, _find(forced[r], inp.ours) if r in forced else None)
        text = render(pl, team, r, a.mode)
        f = out_dir / f"Ronde {r} - contre {inp.opponent}.md"
        f.write_text(text, encoding="utf-8")
        _pdf(f, f"Ronde {r} — {team} contre {inp.opponent}")
        s1 = pl.step(pl.U0, pl.T0, 0)
        link = f"[{f.name}]({f.name.replace(' ', '%20')})"
        dname = f"{s1['d']} (imposé)" if pl.forced else s1["d"]
        index.append(f"| {r} | {inp.opponent} | {sgn(s1['value'])} | {dname} | {s1['e_star']} | {link} |")
        print(f"ronde {r} → {f.relative_to(ROOT)}")
    (out_dir / "00 Index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    main()
