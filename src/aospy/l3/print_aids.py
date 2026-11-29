"""Un seul PDF à imprimer avec les aides de jeu de nos deux équipes (`aospy l3 aides-impression`).

Lit `Aides de jeu/<équipe>/<joueur> (<mode>).pdf` (écrits par `aospy l3 export-lists --pdf`) : une aide
par joueur, en fr-split-simple sauf pour les joueurs de `export_lists.PLAYER_AID_MODE` (SoDarkSnow : en).
Impression recto-verso : une page blanche suit chaque aide au nombre de pages impair, pour que l'aide
suivante commence sur un recto et que les liasses se séparent par joueur (`--recto` : pas de blancs).
Signets par équipe puis par joueur. À relancer après toute régénération d'une aide de jeu.

Nécessite l'extra `[roster]` (pypdf).

Usage : aospy l3 aides-impression [--out FICHIER.pdf] [--recto]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .export_lists import OUR_FOLDERS, PDF_DIR, PLAYER_AID_MODE

DEFAULT_MODE = "fr-split-simple"
DEFAULT_OUT = PDF_DIR / "Aides de jeu Melusior + Vae Victis Vernou.pdf"


def aid_files(pdf_dir: Path = PDF_DIR) -> dict[str, list[Path]]:
    """Aide de jeu retenue par joueur, par équipe (ordre alphabétique des joueurs)."""
    out: dict[str, list[Path]] = {}
    for team, folder in OUR_FOLDERS.items():
        players = sorted({p.name.rsplit(" (", 1)[0] for p in (pdf_dir / folder).glob("* (*).pdf")})
        files = []
        for player in players:
            path = pdf_dir / folder / f"{player} ({PLAYER_AID_MODE.get(player, DEFAULT_MODE)}).pdf"
            if not path.exists():
                raise SystemExit(f"Aide de jeu manquante : {path}")
            files.append(path)
        out[team] = files
    return out


def build(out: Path, duplex: bool = True, pdf_dir: Path = PDF_DIR) -> list[tuple[str, int, bool]]:
    """Écrit le PDF fusionné ; renvoie (aide, nombre de pages, blanc ajouté) par aide."""
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    report = []
    for team, files in aid_files(pdf_dir).items():
        parent = writer.add_outline_item(team, len(writer.pages))
        for path in files:
            start = len(writer.pages)
            writer.append(PdfReader(path))
            writer.add_outline_item(path.stem, start, parent=parent)
            n = len(writer.pages) - start
            blank = duplex and n % 2 == 1
            if blank:
                last = writer.pages[-1].mediabox
                writer.add_blank_page(float(last.width), float(last.height))
            report.append((f"{team} / {path.stem}", n, blank))
    out.parent.mkdir(parents=True, exist_ok=True)
    writer.write(out)
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aospy l3 aides-impression", description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="PDF de sortie (défaut : %(default)s)")
    ap.add_argument("--recto", action="store_true", help="impression recto seul : pas de pages blanches")
    args = ap.parse_args(argv)
    try:
        import pypdf  # noqa: F401
    except ImportError:
        print("Cette commande nécessite l'extra [roster] : pip install -e \".[roster]\"")
        return 1
    report = build(args.out, duplex=not args.recto)
    for name, n, blank in report:
        print(f"{name} : {n} p." + (" + 1 blanche" if blank else ""))
    total = sum(n + blank for _, n, blank in report)
    print(f"Total : {total} pages → {args.out}")
    return 0
