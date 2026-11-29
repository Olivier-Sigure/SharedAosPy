"""Matchups étendus de la L3 : pour chaque paire d'une ronde, le score et sa justification, les hypothèses
du calcul, le plan des deux listes, le « qui tue qui », les cartes de la ronde et la lecture rédigée.

    aospy l3 matchups-etendus [--team Melusior|"Vae Victis Vernou"] [--ronde N] [--no-pdf]

Sortie : `Matchups/Matchups étendus <équipe>/Ronde N — contre X/<joueur>.md` (ses 6 matchups) + un index par
ronde. Rien n'est calculé ici : tout vient de `matchups.evaluate`, `scenario_matchup`, `tactics`, `kills`, `tempo`,
des plans (`Données/combos/`, brouillons `Données/auto/`) et de la lecture rédigée à la main
(`Données/redaction_matchups/<équipe>.json`, clé `"Nous|Eux"`, schéma ci-dessous). Ne pas éditer les `.md`.

Schéma d'une lecture rédigée : `{"auteur", "date", "confiance", "resume", "plan_de_match": [...],
"hypotheses": [...], "bascule": [...], "cartes": {"<clé carte>": "..."}, "a_verifier": [...]}`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import kills, tempo
from . import matchups as mx
from .analysis_files import ALIAS, DEFAULT_ANALYSES
from .scenarios import FILE_NAME

DATA = mx.FOLDER / "Données"
REDACTION = DATA / "redaction_matchups"
NOTE = {2: "++", 1: "+", 0: "=", -1: "−", -2: "−−"}


def _f(v: float) -> str:
    return f"{v:+.1f}".replace("-", "−")


def _team_file(team: str) -> str:
    return team.replace(" ", "_").replace("'", "")


def load_plans() -> dict[str, dict]:
    """Joueur → plan : combos (nos listes et adverses) complétés par le brouillon d'agent s'il existe."""
    plans: dict[str, dict] = {}
    for f in sorted((DATA / "combos").glob("*.json")):
        for p, d in json.loads(f.read_text(encoding="utf-8")).items():
            if not p.startswith("_") and isinstance(d, dict):
                plans[p] = dict(d)
    for f in sorted((DATA / "auto").glob("*/*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        plans.setdefault(d.get("joueur", f.stem), {})["brouillon"] = d
    return plans


def load_redaction() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for f in sorted(REDACTION.glob("*.json")) if REDACTION.exists() else []:
        out.update(json.loads(f.read_text(encoding="utf-8")))
    return out


def analysis_link(player: str, here: Path) -> str | None:
    pref = ALIAS.get(player, player)
    hits = sorted(DEFAULT_ANALYSES.glob(f"*/{pref}-*/**/analyse.md"))
    if not hits:
        return None
    import os

    rel = os.path.relpath(hits[0], here).replace(" ", "%20")
    return f"[analyse.md]({rel})"


def _items(x) -> list[str]:
    if not x:
        return []
    if isinstance(x, str):
        try:
            x = json.loads(x)
        except (ValueError, TypeError):
            return [x]
    return [str(i) for i in x] if isinstance(x, list) else [str(x)]


def plan_lines(al: mx.ArmyList, plan: dict, link: str | None, ours: bool) -> list[str]:
    out = [f"**{al.player}** ({al.faction}, {al.points} pts, {al.n_units} unités)" + (f" — {link}" if link else "")]
    if plan.get("archetype"):
        out.append(f"- *Archétype* : {plan['archetype']}")
    br = plan.get("brouillon", {})
    st = br.get("strategie", {}) if isinstance(br.get("strategie"), dict) else {}
    if plan.get("plan"):
        out.append(f"- *Plan* : {plan['plan']}")
    if st.get("analyse") and not ours:
        out.append(f"- *Lecture du brouillon ({br.get('date', '?')}, à valider)* : {st['analyse']}")
    for lab, key in (("Limites", "limites"),):
        for it in _items(plan.get(key)):
            out.append(f"- *{lab}* : {it}")
    if not ours:
        for it in _items(st.get("contre_jeu")):
            out.append(f"- *Contre-jeu (brouillon)* : {it}")
    for it in _items(st.get("pc")) if not plan.get("strategie") else []:
        out.append(f"- *Points de commandement (brouillon)* : {it}")
    usr = plan.get("strategie") if isinstance(plan.get("strategie"), dict) else None
    if usr:
        for it in _items(usr.get("conclusions")):
            out.append(f"- *Conclusion validée* : {it}")
    note = plan.get("note_plan") or br.get("note_plan_proposee")
    if note is not None:
        src = "combos" if plan.get("note_plan") is not None else "proposée par le brouillon"
        out.append(f"- *Note de plan* : {note}/3 ({src})")
    return out + [""]


def hypotheses(a: mx.ArmyList, b: mx.ArmyList, m: mx.Matchup, plans: dict, cards: list[tuple]) -> list[str]:
    """Hypothèses du calcul, propres à la paire puis générales."""
    out = [
        f"- **Qui charge** : la mobilité relative donne ~{m.att_a.charge_share:.0%} de nos combats après une charge, "
        f"~{m.att_b.charge_share:.0%} des leurs. Si le tempo réel est inverse (ex. leur frappe en profondeur, notre "
        "réception volontaire), le combat bouge de plusieurs points.",
        f"- **Toutes les unités frappent** : l'indice d'attrition ({m.att_a.index:.0%} contre {m.att_b.index:.0%}) "
        "suppose chaque unité au contact de sa cible pondérée ; le moteur ne voit ni le tempo, ni les écrans, ni la "
        "lecture par aile (château + aile rapide).",
        "- **Fiabilité** : dégâts d'armes = 50 % moyenne + 50 % plancher « 2 fois sur 3 ».",
    ]
    for al in (a, b):
        if al.unmatched:
            out.append(f"- **Unités absentes de la base** ({al.player}) : {', '.join(al.unmatched)} — comptées au "
                       "prorata de leurs points dans les ajustements.")
    if m.adj:
        out.append("- **Ajustements nommés** (proposés, à valider sauf mention) : "
                   + " ; ".join(f"{_f(v)} {r}" for v, r in m.adj))
    for al in (a, b):
        p = plans.get(al.player, {})
        if p.get("note_plan") is None:
            nt = p.get("brouillon", {}).get("note_plan_proposee")
            out.append(f"- **Note de plan de {al.player}** : {nt if nt is not None else '?'} proposée, non validée.")
    model = [f"{c} ({who})" for c, aa, ab, _cor, _t in cards for who, x in ((a.player, aa), (b.player, ab))
             if x.source != "main"]
    if model:
        out.append("- **Notes scénario estimées par le modèle** (pas encore lues à la main) : "
                   + ", ".join(model) + ".")
    out += [
        "- **Scénario** : correction = 2 pts de victoire × écart d'aisance des deux listes sur la carte, "
        "chacune centrée sur sa moyenne des 12 cartes (la facilité générale est déjà dans la grille).",
        "- **Tactiques** : 0,5 × écart des pts de tactique attendus (une tentative par famille et par tour) ; "
        "niveaux à la main pour nos 12 listes, modèle pour les adverses ; Domination peu réaliste par défaut.",
        "- **Couche 4 (aptitudes)** : buffs et soins comptés « tout en place » (plafond), branchement à valider.",
    ]
    return out + [""]


def card_rows(a: str, b: str, maps: list[str], sm_, tm, base: int) -> list[tuple]:
    rows = []
    for c in maps:
        aa, ab = sm_.aisance(a, c), sm_.aisance(b, c)
        tac = tm.correction(a, b, c)
        rows.append((c, aa, ab, sm_.correction(a, b, c), tac))
    return rows


def card_lines(a: str, b: str, rows: list[tuple], base: int, tm, scen_names: dict) -> list[str]:
    out = [f"| Carte | Aisance {a} | Aisance {b} | Scénario | Tactiques | Score sur la carte |",
           "|---|---|---|---|---|---|"]
    for c, aa, ab, sc, tac in rows:
        sa = "" if aa.source == "main" else " (modèle)"
        sb = "" if ab.source == "main" else " (modèle)"
        out.append(f"| {scen_names.get(c, c)} | {NOTE[aa.cran]}{sa} | {NOTE[ab.cran]}{sb} | {_f(sc)} | {_f(tac)} "
                   f"| **{_f(base + sc + tac)}** |")
    out.append("")
    for c, aa, ab, _sc, _tac in rows:
        com = [f"{p} : {x.commentaire}" for p, x in ((a, aa), (b, ab)) if x.commentaire]
        if com:
            out.append(f"- *{scen_names.get(c, c)}* — " + " · ".join(com))
    out.append("")
    for p, q in ((a, b), (b, a)):
        ch = tm.choices(p, q, rows[0][0]) if rows else []
        out.append(f"- *Tactiques tentées par {p}* (sur {scen_names.get(rows[0][0], rows[0][0])}) : "
                   + ", ".join(f"{c.tactic} {c.p:.0%}{'' if c.source == 'main' else ' (modèle)'}" for c in ch))
    return out + [""]


def _cell(score: int, r: dict | None) -> str:
    sp = (r or {}).get("score_propose")
    if isinstance(sp, dict) and sp.get("valeur") is not None and int(sp["valeur"]) != score:
        return f"{mx.fmt(score)} → **{mx.fmt(int(sp['valeur']))}**"
    return mx.fmt(score)


def redaction_lines(r: dict | None, scen_names: dict) -> list[str]:
    if not r:
        return ["*Lecture rédigée : à faire (`Données/redaction_matchups/`).*", ""]
    out = [f"*{r.get('auteur', '?')}, {r.get('date', '?')} — confiance : {r.get('confiance', '?')}*", ""]
    if r.get("resume"):
        out += [r["resume"], ""]
    sp = r.get("score_propose")
    if isinstance(sp, dict) and sp.get("valeur") is not None:
        out += [f"**Score proposé par la lecture : {mx.fmt(int(sp['valeur']))}** (grille non modifiée) — "
                f"{sp.get('raison', '')}", ""]
    for title, key in (("Plan de match", "plan_de_match"), ("Hypothèses de la lecture", "hypotheses"),
                       ("Points de bascule", "bascule"), ("À vérifier", "a_verifier")):
        if r.get(key):
            out += [f"*{title}* :"] + [f"- {x}" for x in r[key]] + [""]
    if r.get("cartes"):
        out += ["*Par carte* :"] + [f"- {scen_names.get(c, c)} : {t}" for c, t in r["cartes"].items()] + [""]
    return out


def match_block(a, b, m, cache, plans, red, maps, sm_, tm, scen_names, here) -> list[str]:
    rows = card_rows(a.player, b.player, maps, sm_, tm, m.score)
    finals = " · ".join(f"{scen_names.get(c, c)} {_f(m.score + sc + tac)}" for c, _x, _y, sc, tac in rows)
    head, *detail = mx.match_text(a, b, m, cache).split("\n")
    out = [f"## {a.player} – {b.player} : {mx.fmt(m.score)} ({mx.verdict(m.score)})", "",
           f"Grille du moteur {mx.fmt(m.score)} = combat {_f(m.combat)} + scénario {_f(m.board)} + aptitudes et plan "
           f"{_f(m.apt)} + ajustements {_f(sum(v for v, _ in m.adj))} (borné à ±20). "
           f"Avec la carte jouée : {finals}.", ""]
    arch = plans.get(b.player, {}).get("archetype")
    out += [f"**Liste adverse** — {b.player}, {b.faction}" + (f" ({arch})" if arch else "")
            + f", {b.points} pts, {b.n_units} unités : "
            + " · ".join(f"{e.label} ({e.points})" for e in b.entries) + ".", "",
            "### Lecture", ""]
    out += redaction_lines(red.get(f"{a.player}|{b.player}"), scen_names)
    out += ["### Justification chiffrée", ""] + detail + [""]
    out += ["### Tempo R1-R2", ""] + tempo.lines(a, b)
    out += ["### Hypothèses du calcul", ""] + hypotheses(a, b, m, plans, rows)
    out += ["### Plan adverse (le nôtre : en tête de fichier)", ""]
    out += plan_lines(b, plans.get(b.player, {}), analysis_link(b.player, here), False)
    out += ["### Cartes de la ronde", ""] + card_lines(a.player, b.player, rows, m.score, tm, scen_names)
    out += ["### Qui tue qui", "", "Case = activations pour retirer la cible (buffs « tout en place »).", ""]
    out += kills.match_text(a, b, cache, True, level="####")
    return out


def build(team: str, ronde: int | None, lists, adjustments, cache) -> dict[Path, str]:
    from .scenario_matchup import default as scen_default
    from .tactics import default_model

    S = json.loads((DATA / "scenarios.json").read_text(encoding="utf-8"))
    scen_names = {s["cle"]: f"{s['fr']}" for s in S["scenarios"]}
    sm_, tm = scen_default(), default_model()
    plans, red = load_plans(), load_redaction()
    root = mx.FOLDER / "Matchups" / f"Matchups étendus {FILE_NAME[team]}"
    files: dict[Path, str] = {}
    ours = [lists[p] for p in mx._TEAMS[team]]
    for i, opp in enumerate(mx.SCHEDULE[team], 1):
        if opp is None or (ronde and i != ronde):
            continue
        maps = S["rondes"][str(i)]
        d = root / f"Ronde {i} — contre {opp}"
        theirs = [lists[p] for p in mx._TEAMS[opp]]
        grid = {(a.player, b.player): mx.evaluate(a, b, adjustments, cache) for a in ours for b in theirs}
        idx = [f"# Matchups étendus {team} — Ronde {i}, contre {opp}", "",
               f"Cartes : {', '.join(scen_names.get(c, c) for c in maps)}. Généré par `aospy l3 matchups-etendus`, "
               "ne pas éditer.", "", "| Nous \\ Eux | " + " | ".join(b.player for b in theirs) + " | Lecture rédigée |",
               "|---|" + "---|" * (len(theirs) + 1)]
        for a in ours:
            done = sum(f"{a.player}|{b.player}" in red for b in theirs)
            idx.append(f"| [{a.player}]({mx._md_link(a.player + '.md')}) | "
                       + " | ".join(_cell(grid[(a.player, b.player)].score, red.get(f"{a.player}|{b.player}"))
                                    for b in theirs) + f" | {done}/6 |")
        idx += ["", "*Case : grille du moteur ; « → x » = score proposé par la lecture rédigée (grille non modifiée).*"]
        files[d / "00 Index.md"] = "\n".join(idx + [""])
        for a in ours:
            lines = [f"# {a.player} — Ronde {i}, contre {opp} (matchups étendus)", "",
                     f"*Index : [00 Index]({mx._md_link('00 Index.md')}). Cartes de la ronde : "
                     f"{', '.join(scen_names.get(c, c) for c in maps)}. Score vu de {a.player}, en pts de victoire "
                     "attendus (±3 équilibré, ±8 net).*", "",
                     "Sommaire : " + " · ".join(f"{b.player} {mx.fmt(grid[(a.player, b.player)].score)}"
                                                 for b in theirs), "", "## Notre plan", ""]
            lines += plan_lines(a, plans.get(a.player, {}), analysis_link(a.player, d), True)
            for b in theirs:
                lines += match_block(a, b, grid[(a.player, b.player)], cache, plans, red, maps, sm_, tm,
                                     scen_names, d)
            files[d / f"{a.player}.md"] = "\n".join(lines)
    return files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aospy l3 matchups-etendus", description=__doc__.splitlines()[0])
    ap.add_argument("--team", choices=list(mx.SCHEDULE), help="une seule équipe (défaut : les deux)")
    ap.add_argument("--ronde", type=int, choices=range(1, 6), help="une seule ronde")
    ap.add_argument("--importer", type=Path, metavar="DIR",
                    help="fusionne d'abord les lectures d'agent DIR/<Melusior|Vae_Victis>_R<n>_<joueur>.json")
    ap.add_argument("--no-pdf", action="store_true",
                    help="ne pas refaire les PDF (défaut : un PDF par .md sous "
                         "scratch/output/matchups_etendus/<équipe>/Ronde N — contre X/, extra [roster])")
    args = ap.parse_args(argv)
    if args.importer:
        import_redactions(args.importer)
    from .diag import load

    lists, adjustments, cache = load()
    n = 0
    for team in [args.team] if args.team else list(mx.OUTPUT):
        files = build(team, args.ronde, lists, adjustments, cache)
        for path, text in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            n += 1
        if not args.no_pdf:
            write_pdfs(team, files, clean=args.ronde is None)
    print(f"{n} fichiers écrits sous {mx.FOLDER / 'Matchups'}/Matchups étendus …")
    return 0


def import_redactions(src: Path) -> None:
    """Fusionne les JSON d'agent (un par joueur et par ronde) dans `redaction_matchups/<équipe>.json`."""
    REDACTION.mkdir(parents=True, exist_ok=True)
    for team, short in FILE_NAME.items():
        tag = short.replace(" ", "_")
        parts = sorted(src.glob(f"{tag}_R*_*.json"))
        if not parts:
            continue
        dest = REDACTION / f"{_team_file(team)}.json"
        cur = json.loads(dest.read_text(encoding="utf-8")) if dest.exists() else {}
        for f in parts:
            cur.update(json.loads(f.read_text(encoding="utf-8")))
        dest.write_text(json.dumps(cur, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{dest.name} : {len(cur)} paires ({len(parts)} fichiers importés)")


OUTPUT_DIR = mx.ROOT / "scratch" / "output" / "matchups_etendus"


def write_pdfs(team: str, files: dict[Path, str], clean: bool = False) -> None:
    """L'arborescence des `.md` en PDF (un par fichier) sous
    `scratch/output/matchups_etendus/<équipe>/Ronde N — contre X/` (`clean` : l'ancienne arborescence de
    l'équipe y est d'abord supprimée, pour ne garder que les rondes actuelles)."""
    import shutil

    from aospy.reports.markdown_pdf import build as md_pdf

    mirror = OUTPUT_DIR / FILE_NAME[team]
    if clean and mirror.exists():
        shutil.rmtree(mirror)
    for d in sorted({p.parent for p in files}):
        inputs = [d / "00 Index.md"] + sorted(p for p in files if p.parent == d and p.name != "00 Index.md")
        sub = mirror / d.name
        if sub.exists():
            shutil.rmtree(sub)
        sub.mkdir(parents=True)
        for md in inputs:
            md_pdf(sub / f"{md.stem}.pdf", [md], paysage=True, titre=f"{md.stem} — {team} — {d.name}")
        print("PDF :", sub, f"({len(inputs)} fichiers)")


if __name__ == "__main__":
    sys.exit(main())
